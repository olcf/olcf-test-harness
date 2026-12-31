import argparse as ap
from datetime import datetime, timezone
from typing import List

from oth.config import get_config
from oth.db import (
    Completion,
    Event,
    EventName,
    EventState,
    FinalState,
    Run,
    get_db_hub,
    job_id,
    run_status,
)
from oth.output_hub import oh
from oth.schedulers import create_scheduler
from oth.schedulers.base import JobState

from .status import duration


def update(args: ap.Namespace) -> None:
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
    completed = 0
    for run in runs:
        events = db.get_events(run.run_id)
        completion = db.get_completion(run.run_id)
        label, finished = run_status(events, completion)
        scheduler_job_id = job_id(events)

        if finished:
            continue
        elif label == "BUILDING":
            checked += 1
            oh.log_info(f"Run {run.run_id}: is still building")
            build_start = next(
                event
                for event in events
                if event.name == EventName.BUILD and event.state == EventState.STARTED
            )
            if now - build_start.time_utc > duration(str(get_config().build_timeout)):
                db.log_event(
                    Event(
                        run.run_id,
                        EventName.BUILD,
                        EventState.FAILED,
                        details={"reason": "TIMEOUT"},
                    ),
                    application=run.application,
                    test=run.test,
                )
                failed += 1
                oh.print(
                    f"{run.run_id} {run.application} {run.test}: build took too long, recorded BUILD FAILED."
                )
        elif not scheduler_job_id or not run.scheduler:
            continue
        else:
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

            # if a check event was logged this run would already be complete
            # therefore, jobs that are done should trigger a completion
            if job_status.state is JobState.FAILED:
                # the job may have logged its own failure already
                if (
                    db.get_event(run.run_id, EventName.EXECUTE, EventState.FAILED)
                    is None
                ):
                    db.log_event(
                        Event(
                            run.run_id,
                            EventName.EXECUTE,
                            EventState.FAILED,
                            details={
                                "scheduler_state": job_status.detail,
                            },
                            time_utc=job_status.end_time,
                        ),
                        application=run.application,
                        test=run.test,
                    )
                failed += 1
                oh.print(
                    f"{run.run_id} {run.application} {run.test}: job {scheduler_job_id} "
                    f"failed ({job_status.detail}), recorded EXECUTE FAILED."
                )
                db.log_completion(
                    Completion(
                        run.run_id,
                        FinalState.EXECUTE_FAILED,
                        now,
                        scheduler_job_id,
                        job_status.exit_code,
                    ),
                    application=run.application,
                    test=run.test,
                )
            elif job_status.state is JobState.COMPLETED:
                if (
                    db.get_event(run.run_id, EventName.EXECUTE, EventState.SUCCESSFUL)
                    is None
                ):
                    db.log_event(
                        Event(
                            run.run_id,
                            EventName.EXECUTE,
                            EventState.SUCCESSFUL,
                            time_utc=job_status.end_time,
                        ),
                        application=run.application,
                        test=run.test,
                    )
                completed += 1
                oh.print(
                    f"{run.run_id} {run.application} {run.test}: job {scheduler_job_id} "
                    f"completed, recorded EXECUTE SUCCESSFUL."
                )
                db.log_completion(
                    Completion(
                        run.run_id,
                        FinalState.SUCCESSFUL,
                        now,
                        scheduler_job_id,
                        job_status.exit_code,
                    ),
                    application=run.application,
                    test=run.test,
                )
            else:
                continue

    oh.print(
        f"Checked {checked} unfinished runs, {completed} completed and {failed} failed."
    )
