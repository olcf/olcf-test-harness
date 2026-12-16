#!/usr/bin/env python3
"""Stress-test an OTH database backend under concurrent writers.

Each worker simulates test runs: one run record, a STARTED and SUCCESSFUL event
for each of the four stages, one metrics record and one completion (11 writes
per run). The
report gives write throughput, latency percentiles and errors, then reads every
acknowledged record back through the backend to check that none was lost.

Backends: sqlite (--path is a file), text_file (--path is a directory).
To add one, subclass Backend below and register it in BACKENDS.

Single node, many processes (from the repository root). `run` wipes --path
first, so use a dedicated location:

    python -m scripts.bench_db_write run --backend sqlite --path /lustre/me/bench/oth.sqlite \
        --processes 32 --runs 50

Many nodes, one shared database (what an HPC site actually looks like):

    python -m scripts.bench_db_write prepare --backend text_file --path /lustre/me/bench/tf
    srun -N 8 --ntasks-per-node 16 python -m scripts.bench_db_write worker \
        --backend text_file --path /lustre/me/bench/tf --runs 50
    python -m scripts.bench_db_write report --backend text_file --path /lustre/me/bench/tf

`prepare` and `run` delete any previous database and worker results at --path.
`clean` deletes them without starting anything. Worker stats are written to
<path>.bench/.
"""

import argparse
import json
import os
import random
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from contextlib import closing, suppress
from pathlib import Path
from typing import Any, Dict, List, Tuple, Type

from oth.config import OthctlRuntimeConfig, set_config
from oth.db import (
    Completion,
    Event,
    EventName,
    EventState,
    FinalState,
    Metrics,
    Run,
)
from oth.db.schema import DatabaseBackend, DatabaseError
from oth.db.sqlite import SQLiteDatabase
from oth.db.text_file import TextFileDatabase
from oth.libraries.output_hub import oh

STATES: Tuple[EventState, ...] = (EventState.STARTED, EventState.SUCCESSFUL)
EVENTS_PER_RUN: int = len(EventName) * len(STATES)


LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


# To add a backend, subclass Backend and add it to BACKENDS.
class Backend:
    """How the benchmark creates, wipes and inspects one kind of database."""

    key: str = ""
    prefix: str = ""  # config key prefix: OTHCTL_DB_<prefix>_*
    log_level: str = "WARNING"  # set from --log-level

    @classmethod
    def environ(cls, path: Path) -> Dict[str, str]:
        enabled = {"SQLITE": "0", "TF": "0"}
        enabled[cls.prefix] = "1"
        return {
            "OTHCTL_LOG_LEVEL": cls.log_level,
            "OTHCTL_MACHINE": "minimal_machine",
            "OTHCTL_SCHEDULER_TYPE": "slurm",
            "OTHCTL_PATH_TO_TESTS": "/tmp/oth-tests",
            "OTHCTL_USE_CONFIG_FILE": "0",
            "OTHCTL_DB_SQLITE_ENABLE": enabled["SQLITE"],
            "OTHCTL_DB_TF_ENABLE": enabled["TF"],
            f"OTHCTL_DB_{cls.prefix}_PATH": str(path),
        }

    @classmethod
    def open(cls, path: Path) -> DatabaseBackend:
        raise NotImplementedError

    @classmethod
    def wipe(cls, path: Path) -> None:
        raise NotImplementedError

    @classmethod
    def is_empty(cls, path: Path) -> bool:
        """True if nothing exists at path yet."""
        raise NotImplementedError

    @classmethod
    def integrity(cls, path: Path) -> List[str]:
        """Backend-specific problems found in the stored data (none is fine)."""
        return []


class SQLiteBackend(Backend):
    key = "sqlite"
    prefix = "SQLITE"

    @classmethod
    def open(cls, path: Path) -> DatabaseBackend:
        cfg = OthctlRuntimeConfig(environ=cls.environ(path))
        set_config(cfg)
        oh.configure_from_config(cfg)
        return SQLiteDatabase()

    @classmethod
    def wipe(cls, path: Path) -> None:
        if path.is_dir():
            raise SystemExit(f"{path} is a directory; sqlite needs a file path")
        # also the side files SQLite creates next to the database
        for suffix in ("", "-journal", "-wal", "-shm"):
            _unlink(Path(str(path) + suffix))

    @classmethod
    def is_empty(cls, path: Path) -> bool:
        return not path.exists()

    @classmethod
    def integrity(cls, path: Path) -> List[str]:
        with closing(sqlite3.connect(str(path))) as conn:
            result = conn.execute("PRAGMA integrity_check").fetchone()[0]
        return [] if result == "ok" else [f"integrity_check: {result}"]


class TextFileBackend(Backend):
    key = "text_file"
    prefix = "TF"

    @classmethod
    def open(cls, path: Path) -> DatabaseBackend:
        cfg = OthctlRuntimeConfig(environ=cls.environ(path))
        set_config(cfg)
        oh.configure_from_config(cfg)
        return TextFileDatabase()

    @classmethod
    def wipe(cls, path: Path) -> None:
        if not path.exists():
            return
        if not path.is_dir():
            raise SystemExit(f"{path} is a file; text_file needs a directory path")
        is_database = any(path.glob(f"{TextFileDatabase._VERSION_PREFIX}*"))
        if any(path.iterdir()) and not is_database:
            # never rmtree a directory that is not obviously a text file database
            raise SystemExit(
                f"refusing to delete {path}: not an OTH text file database"
            )
        shutil.rmtree(str(path))

    @classmethod
    def is_empty(cls, path: Path) -> bool:
        return not path.exists() or not any(path.iterdir())


BACKENDS: Dict[str, Type[Backend]] = {
    b.key: b for b in (SQLiteBackend, TextFileBackend)
}


def _unlink(path: Path) -> None:
    # Path.unlink(missing_ok=) needs Python 3.8
    with suppress(FileNotFoundError):
        path.unlink()


def results_dir(path: Path) -> Path:
    return path.parent / (path.name + ".bench")


def wipe_all(backend: Type[Backend], path: Path) -> None:
    backend.wipe(path)
    out = results_dir(path)
    if out.is_dir():
        shutil.rmtree(str(out))


def timed(latencies: List[float], errors: Counter, call, *args) -> bool:
    start = time.perf_counter()
    try:
        call(*args)
    except (DatabaseError, sqlite3.Error, OSError) as exc:
        errors[f"{type(exc).__name__}: {exc}"] += 1
        return False
    latencies.append(time.perf_counter() - start)
    return True


def worker(args: argparse.Namespace) -> None:
    label = f"{socket.gethostname()}-{os.getpid()}"
    latencies: List[float] = []
    errors: Counter = Counter()
    acked: List[Dict[str, Any]] = []

    wall_start = time.perf_counter()
    db = BACKENDS[args.backend].open(args.path)
    for _ in range(args.runs):
        run = Run("bench", "stress", "/src", "/run", "/build", "u", label, "m")
        if not timed(latencies, errors, db.log_run, run):
            continue  # without its run, the other writes would only fail
        entry: Dict[str, Any] = {
            "run_id": str(run.run_id),
            "events": 0,
            "metrics": False,
            "completion": False,
        }
        acked.append(entry)
        for name in EventName:
            for state in STATES:
                if timed(
                    latencies, errors, db.log_event, Event(run.run_id, name, state)
                ):
                    entry["events"] += 1
        entry["metrics"] = timed(
            latencies,
            errors,
            db.log_metrics,
            Metrics(run.run_id, {"flops": 1.5e9, "seconds": 12.3, "ok": True}),
        )
        entry["completion"] = timed(
            latencies,
            errors,
            db.log_completion,
            Completion(run.run_id, FinalState.SUCCESSFUL, job_id="12345", exit_code=0),
        )
        # a random pause per run keeps the workers from writing in lockstep
        time.sleep(random.uniform(*args.think))
    wall = time.perf_counter() - wall_start

    out = results_dir(args.path)
    out.mkdir(parents=True, exist_ok=True)
    (out / (label + ".json")).write_text(
        json.dumps(
            {
                "worker": label,
                "wall_s": wall,
                "latencies_s": latencies,
                "errors": dict(errors),
                "acked": acked,
            }
        )
    )


def percentile(sorted_values: List[float], pct: float) -> float:
    return sorted_values[min(len(sorted_values) - 1, int(len(sorted_values) * pct))]


def report(args: argparse.Namespace) -> int:
    backend = BACKENDS[args.backend]
    files = sorted(results_dir(args.path).glob("*.json"))
    if not files:
        print(f"No worker results in {results_dir(args.path)}")
        return 2

    latencies: List[float] = []
    errors: Counter = Counter()
    acked: List[Dict[str, Any]] = []
    wall = 0.0
    for file in files:
        stats = json.loads(file.read_text())
        latencies += stats["latencies_s"]
        errors.update(stats["errors"])
        acked += stats["acked"]
        wall = max(wall, stats["wall_s"])

    latencies.sort()
    print(f"backend        : {args.backend} ({args.path})")
    print(f"workers        : {len(files)}")
    print(f"writes ok      : {len(latencies)}")
    print(f"writes failed  : {sum(errors.values())}")
    print(f"slowest worker : {wall:.2f} s")
    print(f"throughput     : {len(latencies) / wall:.1f} writes/s (aggregate)")
    if latencies:
        print(
            "latency (ms)   : "
            + "  ".join(
                f"{label} {percentile(latencies, p) * 1000:.1f}"
                for label, p in (("p50", 0.5), ("p95", 0.95), ("p99", 0.99))
            )
            + f"  max {latencies[-1] * 1000:.1f}"
        )
    for message, count in errors.most_common(5):
        print(f"  error x{count}: {message}")

    # Read back every acknowledged record through the backend itself
    problems: List[str] = backend.integrity(args.path)
    db = backend.open(args.path)
    missing = 0
    for entry in acked:
        if db.get_run(entry["run_id"]) is None:
            missing += 1
        missing += max(0, entry["events"] - len(db.get_events(entry["run_id"])))
        if entry["metrics"] and db.get_metrics(entry["run_id"]) is None:
            missing += 1
        if entry["completion"] and db.get_completion(entry["run_id"]) is None:
            missing += 1
    if missing:
        problems.append(f"{missing} acknowledged records are missing")
    if errors:
        problems.append("some writes raised errors")
    print(f"read back      : {len(acked)} runs checked, {missing} missing")
    print(
        "RESULT         : " + ("FAIL - " + "; ".join(problems) if problems else "PASS")
    )
    return 1 if problems else 0


def prepare(args: argparse.Namespace) -> int:
    wipe_all(BACKENDS[args.backend], args.path)
    args.path.parent.mkdir(parents=True, exist_ok=True)
    # Create the database once so workers do not all race to initialize it
    BACKENDS[args.backend].open(args.path)
    return 0


def clean(args: argparse.Namespace) -> int:
    wipe_all(BACKENDS[args.backend], args.path)
    return 0


def run_local(args: argparse.Namespace) -> int:
    prepare(args)
    command = [
        sys.executable,
        "-m",
        "scripts.bench_db_write",
        "worker",
        "--backend",
        args.backend,
        "--log-level",
        args.log_level,
        "--path",
        str(args.path),
        "--runs",
        str(args.runs),
        "--think",
        str(args.think[0]),
        str(args.think[1]),
    ]
    procs = [subprocess.Popen(command) for _ in range(args.processes)]
    if any(proc.wait() != 0 for proc in procs):
        print("a worker crashed", file=sys.stderr)
    return report(args)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command")
    sub.required = True  # the required= keyword was added in Python 3.7
    for name, func, help_text in (
        ("run", run_local, "wipe, spawn local workers, then report"),
        ("prepare", prepare, "wipe and create an empty database"),
        ("worker", None, "one writer process (launch many, e.g. with srun)"),
        ("report", report, "aggregate worker results and verify the database"),
        ("clean", clean, "delete the database and worker results"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--backend", choices=sorted(BACKENDS), default="text_file")
        p.add_argument("--path", type=Path, required=True, help="database location")
        p.add_argument(
            "--log-level",
            choices=LOG_LEVELS,
            type=str.upper,
            default="WARNING",
            help="oth log level",
        )
        if name in ("run", "worker"):
            p.add_argument("--runs", type=int, default=50, help="runs per worker")
            p.add_argument(
                "--think",
                type=float,
                nargs=2,
                metavar=("MIN", "MAX"),
                default=(0.0, 0.0),
                help="each worker sleeps a random MIN..MAX seconds after every run",
            )
        if name == "run":
            p.add_argument("--processes", type=int, default=16)
        p.set_defaults(func=func)

    args = parser.parse_args()
    args.path = args.path.resolve()
    Backend.log_level = args.log_level
    if "think" in args and not 0 <= args.think[0] <= args.think[1]:
        parser.error("--think needs 0 <= MIN <= MAX")
    if args.command == "worker":
        worker(args)
        return 0
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
