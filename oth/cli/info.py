import argparse as ap
import json
import sys
from datetime import datetime, timezone
from typing import List, Optional, Tuple
from uuid import UUID

from oth.db import Completion, Event, Metrics, Run, get_db_hub, job_id, run_status
from oth.libraries.output_hub import oh
from oth.libraries.output_hub.terminal import is_terminal

from .display import color_status, format_duration, format_table, local_time


def _field(name: str, value: object) -> None:
    oh.print(f"{(name + ':').ljust(13)} {value}")


def _timing(run: Run, completion: Optional[Completion]) -> Tuple[str, str]:
    """The finish time and the duration of the run, or what stands in for them."""
    if completion is not None:
        finished: str = local_time(completion.time_utc)
        return finished, format_duration(completion.time_utc - run.time_utc)

    so_far: str = format_duration(datetime.now(timezone.utc) - run.time_utc)
    return "-", f"{so_far} so far"


def info(args: ap.Namespace) -> None:
    try:
        run_id: UUID = UUID(args.run_id)
    except ValueError:
        sys.exit(f"othctl info: {args.run_id!r} is not a valid run id (a UUID)")

    db = get_db_hub()
    run: Optional[Run] = db.get_run(run_id)
    if run is None:
        sys.exit(f"othctl info: no run '{run_id}' in the database")

    events: List[Event] = db.get_events(run_id)
    metrics: Optional[Metrics] = (
        db.get_metrics(run_id) if args.json or args.long else None
    )
    completion: Optional[Completion] = db.get_completion(run_id)
    label, _ = run_status(events, completion)

    if args.json:
        report = {
            "run": run.as_dict(),
            "status": label,
            "events": [event.as_dict() for event in events],
            "metrics": None if metrics is None else metrics.as_dict(),
            "completion": None if completion is None else completion.as_dict(),
        }
        oh.print(json.dumps(report, indent=2))
        return

    finished_at, duration = _timing(run, completion)
    exit_code = None if completion is None else completion.exit_code

    _field("Run ID", run.run_id)
    _field("Application", run.application)
    _field("Test", run.test)
    _field("Status", color_status(label) if is_terminal(sys.stdout) else label)
    if not args.long:
        return
    if run.run_tag:
        _field("Run tag", run.run_tag)

    oh.print("")
    _field("Started", local_time(run.time_utc))
    _field("Finished", finished_at)
    _field("Duration", duration)
    _field("Scheduler", run.scheduler or "-")
    _field("Account", run.scheduler_account or "-")
    _field("Job ID", job_id(events) or "-")
    if exit_code is not None:
        _field("Exit code", exit_code)

    oh.print("")
    _field("User", run.launch_user)
    _field("Host", run.launch_host)
    _field("Machine", run.machine)
    _field("Test path", run.path_to_test)
    _field("Run path", run.path_to_run)
    _field("Build path", run.path_to_build)

    oh.print("\nEvents:")
    if events:
        oh.print(
            format_table(
                ("TIME", "T+", "EVENT", "STATE", "DETAILS"),
                [
                    (
                        local_time(e.time_utc),
                        "+" + format_duration(e.time_utc - run.time_utc),
                        e.name.value,
                        e.state.value,
                        "-" if e.details is None else json.dumps(e.details),
                    )
                    for e in events
                ],
            )
        )
    else:
        oh.print("  none")

    oh.print("\nMetrics:")
    if metrics is None or not metrics.metrics:
        oh.print("  none")
    else:
        width: int = max(len(key) for key in metrics.metrics)
        for key in sorted(metrics.metrics):
            oh.print(f"  {key.ljust(width)} = {metrics.metrics[key]}")
