import argparse as ap
from datetime import datetime, timezone
from typing import List

from oth.db import Event, EventName, EventState, Run, get_db_hub, job_id, run_status
from oth.libraries.output_hub import oh
from oth.schedulers import create_scheduler
from oth.schedulers.base import JobState


def update(args: ap.Namespace) -> None:
    """Ask the schedulers about the unfinished runs, and record the ones whose
    job failed without telling the harness."""
    db = get_db_hub()
    now = datetime.now(timezone.utc)

    runs: List[Run] = db.get_runs(
        start=now - args.start,
        end=now - args.end,
        application=args.application,
        test=args.test,
    )

    checked = 0
    failed = 0
    for run in runs:
        events = db.get_events(run.run_id)
        _, finished = run_status(events, db.get_completion(run.run_id))
        scheduler_job_id = job_id(events)
        # Local runs have no job, and finished runs have nothing left to learn
        if finished or not scheduler_job_id or not run.scheduler:
            continue

        try:
            scheduler = create_scheduler(run.scheduler)
        except TypeError as e:
            oh.log_error(f"Run {run.run_id}: {e}")
            continue

        checked += 1
        job_status = scheduler.get_job_status(scheduler_job_id)
        oh.log_info(
            f"Run {run.run_id}: job {scheduler_job_id} is "
            f"{job_status.state.value} {job_status.detail}"
        )
        if job_status.state is not JobState.FAILED:
            continue

        db.log_event(
            Event(
                run.run_id,
                EventName.EXECUTE,
                EventState.FAILED,
                details={
                    "scheduler_state": job_status.detail,
                },
            )
        )
        failed += 1
        oh.print(
            f"{run.run_id} {run.application} {run.test}: job {scheduler_job_id} "
            f"failed ({job_status.detail}), recorded EXECUTE FAILED."
        )

    oh.print(f"Checked {checked} unfinished runs, {failed} failed.")
