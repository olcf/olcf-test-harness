#!/usr/bin/env python3
"""Create a sample database for manual inspection, on any backend.

From the repository root:

    python -m scripts.make_sample_db [--backend text_file|sqlite] [PATH]
"""

import argparse
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

from oth.db import Event, EventName, EventState, Metrics, Run
from oth.db.helpers import completion_of, final_state_of_run
from oth.db.schema import DatabaseBackend

from .bench_db_write import BACKENDS


def populate(db: DatabaseBackend) -> None:
    """Write a mix of completed, failed, and outstanding runs."""
    stages = (
        (EventName.BUILD, 30),
        (EventName.SUBMIT, 5),
        (EventName.EXECUTE, 180),
        (EventName.CHECK, 15),
    )
    examples = (
        ("lammps", "smoke", EventName.CHECK, EventState.SUCCESSFUL, None),
        ("lammps", "gpu", EventName.EXECUTE, EventState.STARTED, None),
        (
            "gromacs",
            "smoke",
            EventName.BUILD,
            EventState.FAILED,
            "Compiler exited with status 1",
        ),
        ("wrf", "scaling", EventName.SUBMIT, EventState.SUCCESSFUL, None),
        (
            "lammps",
            "gpu",
            EventName.CHECK,
            EventState.FAILED,
            "Energy outside tolerance",
        ),
        ("wrf", "smoke", EventName.CHECK, EventState.SUCCESSFUL, None),
        ("gromacs", "smoke", None, None, None),
        ("wrf", "scaling", EventName.CHECK, EventState.SUCCESSFUL, None),
    )
    now = datetime.now(timezone.utc)
    for index, (application, test, last_stage, last_state, error) in enumerate(
        examples
    ):
        # Keep most runs inside the default status window and one outside it.
        age = timedelta(minutes=15 + index * 40) if index < 7 else timedelta(days=2)
        started = now - age
        run = Run(
            application,
            test,
            Path("/tmp/oth-sample/apps") / application,
            Path("/tmp/oth-sample/runs") / application / test / str(index + 1),
            Path("/tmp/oth-sample/builds") / application,
            "sample-user",
            "sample-host",
            "sample-machine",
            time_utc=started,
            scheduler="slurm",
        )
        db.log_run(run)
        if last_stage is None:
            continue

        time_utc = started
        for name, seconds in stages:
            db.log_event(Event(run.run_id, name, EventState.STARTED, time_utc))
            if name is last_stage and last_state is EventState.STARTED:
                break

            time_utc += timedelta(seconds=seconds)
            state = (
                last_state if name is last_stage else None
            ) or EventState.SUCCESSFUL
            details = None
            if state is EventState.FAILED:
                details = {"message": error}
            elif name is EventName.SUBMIT:
                details = {"job_id": str(42000 + index)}
            event = Event(run.run_id, name, state, time_utc, details=details)
            db.log_event(event)
            if name is EventName.CHECK:
                failed = int(state is EventState.FAILED)
                db.log_metrics(
                    Metrics(
                        run.run_id,
                        {
                            "duration_seconds": (time_utc - started).total_seconds(),
                            "checks_passed": 16 - failed,
                            "checks_failed": failed,
                        },
                        time_utc,
                    )
                )
            # Nothing can be written to a run after its completion
            final_state = final_state_of_run(event)
            if final_state is not None:
                submit = db.get_event(
                    run.run_id, EventName.SUBMIT, EventState.SUCCESSFUL
                )
                db.log_completion(completion_of(event, final_state, submit))

            if name is last_stage:
                break
            time_utc += timedelta(seconds=5)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a sample database.")
    parser.add_argument("--backend", choices=sorted(BACKENDS), default="text_file")
    parser.add_argument(
        "path",
        metavar="PATH",
        nargs="?",
        type=Path,
        help="where to create it: a file for sqlite, a directory for text_file "
        "(default: ./oth_sample_tf or ./oth_sample.sqlite)",
    )
    args = parser.parse_args()
    backend = BACKENDS[args.backend]
    default = {"sqlite": "oth_sample.sqlite", "text_file": "oth_sample_tf"}
    path = (args.path or Path(default.get(args.backend, "oth_sample"))).resolve()
    if not backend.is_empty(path):
        parser.error(f"already exists, will not overwrite: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)

    db = backend.open(path)
    populate(db)
    runs = db.get_runs()
    print(f"Wrote {len(runs)} sample runs to {path}")
    print("\nPoint othctl at the sample database in this shell:")
    for key, value in backend.environ(path).items():
        if key in ("OTHCTL_MACHINE", "OTHCTL_PATH_TO_TESTS"):
            continue  # only needed by the scripts, not by othctl status
        print(f"  export {key}={shlex.quote(value)}")
    print("  python -m oth.cli.othctl status --start 7d")
    print(f"  python -m oth.cli.othctl info {runs[0].run_id}")


if __name__ == "__main__":
    main()
