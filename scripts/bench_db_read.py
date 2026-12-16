#!/usr/bin/env python3
"""Measure OTH database read performance.

Populates a database with runs spread over a time window, several applications
and several tests, then times each read the harness makes: get_run, get_events,
get_metrics, get_completion and get_runs with and without a time range, application/test
filters. Every query is repeated, and the report gives p50, p95 and
mean latency plus the number of rows returned.

Backends are those of scripts.bench_db_write: sqlite (--path is a file), text_file
(--path is a directory). From the repository root. `populate` wipes --path
first, so use a dedicated location:

    python -m scripts.bench_db_read populate --backend text_file --path /lustre/me/bench/tf \
        --runs 5000 --days 30 --processes 16
    python -m scripts.bench_db_read read --backend text_file --path /lustre/me/bench/tf

`run` does both. `read` never writes, so it can be pointed at any existing
database (a real one, or one filled by scripts.bench_db_write) and repeated.

Reads of a file that was just written come from the OS page cache. For a cold
cache, run `read` from a node that did not write the data, or drop the caches
first (needs root). Use --repeat 1 to see the first-read cost only.
"""

import argparse
import multiprocessing
import random
import statistics
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
from uuid import UUID

from oth.db import (
    Completion,
    Event,
    EventName,
    EventState,
    FinalState,
    Metrics,
    Run,
)
from scripts.bench_db_write import BACKENDS, LOG_LEVELS, Backend, wipe_all

APPLICATIONS: Tuple[str, ...] = ("alpha", "bravo", "charlie", "delta")
TESTS: Tuple[str, ...] = ("build", "smoke", "scaling", "regression", "io")
STATES: Tuple[EventState, ...] = (EventState.STARTED, EventState.SUCCESSFUL)
SEED: int = 12345


def populate_chunk(args: Tuple[str, Path, int, int, int, float]) -> List[str]:
    """Write `count` runs, with events and metrics, from one process."""
    backend_key, path, count, days, seed, now = args
    rng = random.Random(seed)
    end = datetime.fromtimestamp(now, timezone.utc)
    db = BACKENDS[backend_key].open(path)
    run_ids: List[str] = []
    for _ in range(count):
        when = end - timedelta(seconds=rng.uniform(0, days * 86400))
        run = Run(
            rng.choice(APPLICATIONS),
            rng.choice(TESTS),
            "/src",
            "/run",
            "/build",
            "u",
            "h",
            "m",
            time_utc=when,
        )
        db.log_run(run)
        for name in EventName:
            for state in STATES:
                db.log_event(Event(run.run_id, name, state, time_utc=when))
        db.log_metrics(Metrics(run.run_id, {"flops": 1.5e9, "seconds": 12.3}))
        db.log_completion(
            Completion(
                run.run_id,
                FinalState.SUCCESSFUL,
                time_utc=when,
                job_id="12345",
                exit_code=0,
            )
        )
        run_ids.append(str(run.run_id))
    return run_ids


def populate(args: argparse.Namespace) -> int:
    backend = BACKENDS[args.backend]
    wipe_all(backend, args.path)
    args.path.parent.mkdir(parents=True, exist_ok=True)
    backend.open(args.path)  # create it once so workers do not race to initialize

    now = time.time()
    share, extra = divmod(args.runs, args.processes)
    jobs = [
        (
            args.backend,
            args.path,
            share + (1 if i < extra else 0),
            args.days,
            SEED + i,
            now,
        )
        for i in range(args.processes)
    ]
    start = time.perf_counter()
    with multiprocessing.Pool(args.processes) as pool:
        written = sum(len(ids) for ids in pool.map(populate_chunk, jobs))
    elapsed = time.perf_counter() - start
    print(
        f"populated      : {written} runs over {args.days} days in {elapsed:.1f} s "
        f"({written / elapsed:.1f} runs/s)"
    )
    return 0


def percentile(sorted_values: List[float], pct: float) -> float:
    return sorted_values[min(len(sorted_values) - 1, int(len(sorted_values) * pct))]


def measure(
    repeat: int, call: Callable[[], object]
) -> Tuple[List[float], Optional[int]]:
    """Time `call` `repeat` times; also return len() of its last result."""
    latencies: List[float] = []
    rows: Optional[int] = None
    for _ in range(repeat):
        start = time.perf_counter()
        result = call()
        latencies.append(time.perf_counter() - start)
        if isinstance(result, list):
            rows = len(result)
    latencies.sort()
    return latencies, rows


def read(args: argparse.Namespace) -> int:
    backend = BACKENDS[args.backend]
    if backend.is_empty(args.path):
        print(f"No database at {args.path}; run `populate` first")
        return 2
    db = backend.open(args.path)
    rng = random.Random(SEED)

    everything = db.get_runs()
    if not everything:
        print("The database has no runs")
        return 2
    newest = everything[0].time_utc
    oldest = everything[-1].time_utc
    span = newest - oldest
    application = everything[0].application
    test = everything[0].test
    sample = [run.run_id for run in rng.sample(everything, min(200, len(everything)))]
    print(
        f"backend        : {args.backend} ({args.path})\n"
        f"runs           : {len(everything)} from {oldest:%Y-%m-%d %H:%M} "
        f"to {newest:%Y-%m-%d %H:%M} UTC\n"
        f"repeat         : {args.repeat} per query\n"
    )

    # Point reads take a different random run each call, so the same file is not
    # read twice in a row.
    def pick() -> UUID:
        return sample[rng.randrange(len(sample))]

    queries: List[Tuple[str, Callable[[], object]]] = [
        ("get_run", lambda: db.get_run(pick())),
        ("get_events", lambda: db.get_events(pick())),
        ("get_metrics", lambda: db.get_metrics(pick())),
        ("get_completion", lambda: db.get_completion(pick())),
        ("get_runs  all", lambda: db.get_runs()),
        (
            "get_runs  last 1 h",
            lambda: db.get_runs(start=newest - timedelta(hours=1)),
        ),
        (
            "get_runs  last 1 d",
            lambda: db.get_runs(start=newest - timedelta(days=1)),
        ),
        (
            "get_runs  middle 10% of span",
            lambda: db.get_runs(
                start=oldest + span * 0.45,
                end=oldest + span * 0.55,
            ),
        ),
        (
            f"get_runs  application={application}",
            lambda: db.get_runs(application=application),
        ),
        (
            "get_runs  application+test, last 1 d",
            lambda: db.get_runs(
                start=newest - timedelta(days=1),
                application=application,
                test=test,
            ),
        ),
    ]

    # "all" over a large database is slow; fewer repeats keep the script usable
    slow = {"get_runs  all", f"get_runs  application={application}"}
    results: Dict[str, Tuple[List[float], Optional[int]]] = {}
    print(f"{'query':<42}{'rows':>8}{'p50 ms':>10}{'p95 ms':>10}{'mean ms':>10}")
    for label, call in queries:
        repeat = min(args.repeat, args.slow_repeat) if label in slow else args.repeat
        latencies, rows = measure(repeat, call)
        results[label] = (latencies, rows)
        print(
            f"{label:<42}{'' if rows is None else rows:>8}"
            f"{percentile(latencies, 0.5) * 1000:>10.2f}"
            f"{percentile(latencies, 0.95) * 1000:>10.2f}"
            f"{statistics.mean(latencies) * 1000:>10.2f}"
        )
    return 0


def run_both(args: argparse.Namespace) -> int:
    populate(args)
    return read(args)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command")
    sub.required = True  # the required= keyword was added in Python 3.7
    for name, func, help_text in (
        ("run", run_both, "populate, then read"),
        ("populate", populate, "wipe --path and fill it with runs"),
        ("read", read, "time reads against an existing database"),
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
        if name in ("run", "populate"):
            p.add_argument("--runs", type=int, default=2000, help="runs to create")
            p.add_argument(
                "--days",
                type=int,
                default=30,
                help="spread the runs over this many days",
            )
            p.add_argument("--processes", type=int, default=8, help="writers")
        if name in ("run", "read"):
            p.add_argument("--repeat", type=int, default=20, help="repeats per query")
            p.add_argument(
                "--slow-repeat",
                type=int,
                default=3,
                help="repeats for the queries that read every run",
            )
        p.set_defaults(func=func)

    args = parser.parse_args()
    args.path = args.path.resolve()
    Backend.log_level = args.log_level  # inherited by the forked populate workers
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
