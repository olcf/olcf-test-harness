from argparse import Namespace
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import pytest

from oth.cli import update as update_module
from oth.db import Event, EventName, EventState, FinalState, Run, get_db_hub
from oth.schedulers.base import BaseScheduler, JobState, JobStatus

FAILED = JobState.FAILED


class StubScheduler(BaseScheduler):
    def __init__(self, states: Dict[str, JobStatus]):
        super().__init__()
        self.states = states
        self.asked: List[str] = []

    def submit_job(self, job) -> int:
        return 0

    def get_job_status(self, job_id: str) -> JobStatus:
        self.asked.append(job_id)
        return self.states.get(job_id, JobStatus(JobState.UNKNOWN))


def make_run(
    run_id: str,
    events: List[Event],
    scheduler: Optional[str] = "slurm",
) -> Run:
    run = Run(
        "app",
        "test",
        "/a",
        f"/a/test/Run_Archive/{run_id}",
        "/build",
        "user",
        "host",
        "machine",
        run_id=run_id,
        scheduler=scheduler,
    )
    db = get_db_hub()
    db.log_run(run)
    for event in events:
        db.log_event(event)
    return run


def submitted(run_id: str, job_id: str = "42") -> List[Event]:
    return [
        Event(run_id, EventName.BUILD, EventState.STARTED),
        Event(run_id, EventName.BUILD, EventState.SUCCESSFUL),
        Event(run_id, EventName.SUBMIT, EventState.STARTED),
        Event(
            run_id, EventName.SUBMIT, EventState.SUCCESSFUL, details={"job_id": job_id}
        ),
    ]


def run_update(monkeypatch, scheduler: StubScheduler) -> None:
    monkeypatch.setattr(update_module, "create_scheduler", lambda _type: scheduler)
    update_module.update(
        Namespace(
            start=timedelta(days=1), end=timedelta(0), application=None, test=None
        )
    )


RUN_A = "0197c0a2-7d3e-7000-8000-00000000000a"
RUN_B = "0197c0a2-7d3e-7000-8000-00000000000b"


def states_of(run_id: str) -> List[str]:
    return [f"{e.name.value} {e.state.value}" for e in get_db_hub().get_events(run_id)]


# ---------------------------------------------------------------------------
# Jobs that failed
# ---------------------------------------------------------------------------


def test_failed_job_is_recorded(monkeypatch, capsys) -> None:
    make_run(RUN_A, submitted(RUN_A, "42"))
    scheduler = StubScheduler({"42": JobStatus(FAILED, "TIMEOUT")})
    run_update(monkeypatch, scheduler)

    assert scheduler.asked == ["42"]
    event = get_db_hub().get_event(RUN_A, EventName.EXECUTE, EventState.FAILED)
    assert event is not None
    assert event.details == {"scheduler_state": "TIMEOUT"}
    assert "TIMEOUT" in capsys.readouterr().out


def test_updating_again_does_not_ask_or_record_twice(monkeypatch) -> None:
    make_run(RUN_A, submitted(RUN_A))
    scheduler = StubScheduler({"42": JobStatus(FAILED, "TIMEOUT")})
    run_update(monkeypatch, scheduler)
    run_update(monkeypatch, scheduler)

    assert scheduler.asked == ["42"]  # the second time the run was finished
    assert states_of(RUN_A).count("EXECUTE FAILED") == 1


@pytest.mark.parametrize(
    "state", [JobState.PENDING, JobState.RUNNING, JobState.UNKNOWN]
)
def test_other_states_record_nothing(monkeypatch, state) -> None:
    make_run(RUN_A, submitted(RUN_A))
    run_update(monkeypatch, StubScheduler({"42": JobStatus(state)}))
    assert states_of(RUN_A)[-1] == "SUBMIT SUCCESSFUL"


# ---------------------------------------------------------------------------
# Runs that are not asked
# ---------------------------------------------------------------------------


def test_finished_and_local_runs_are_not_asked(monkeypatch) -> None:
    done = submitted(RUN_A) + [Event(RUN_A, EventName.CHECK, EventState.SUCCESSFUL)]
    make_run(RUN_A, done)
    # a local run has no scheduler and no job id
    make_run(RUN_B, [Event(RUN_B, EventName.BUILD, EventState.SUCCESSFUL)], None)
    scheduler = StubScheduler({"42": JobStatus(FAILED, "TIMEOUT")})
    run_update(monkeypatch, scheduler)

    assert scheduler.asked == []
    assert "EXECUTE FAILED" not in states_of(RUN_A) + states_of(RUN_B)


def test_unsupported_scheduler_is_skipped(capsys) -> None:
    make_run(RUN_A, submitted(RUN_A), scheduler="nonsense")
    update_module.update(
        Namespace(
            start=timedelta(days=1), end=timedelta(0), application=None, test=None
        )
    )
    assert "EXECUTE FAILED" not in states_of(RUN_A)
    assert "Checked 0 unfinished runs" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Jobs that completed, and events the job already logged
# ---------------------------------------------------------------------------

DONE = JobStatus(JobState.COMPLETED, "COMPLETED", 0)


def test_completed_job_completes_the_run(monkeypatch) -> None:
    make_run(RUN_A, submitted(RUN_A))
    run_update(monkeypatch, StubScheduler({"42": DONE}))

    assert states_of(RUN_A)[-1] == "EXECUTE SUCCESSFUL"
    completion = get_db_hub().get_completion(RUN_A)
    assert completion is not None
    assert completion.final_state is FinalState.SUCCESSFUL
    assert (completion.job_id, completion.exit_code) == ("42", 0)


def test_completed_job_does_not_log_execute_successful_twice(monkeypatch) -> None:
    events = submitted(RUN_A) + [Event(RUN_A, EventName.EXECUTE, EventState.SUCCESSFUL)]
    make_run(RUN_A, events)
    run_update(monkeypatch, StubScheduler({"42": DONE}))

    assert states_of(RUN_A).count("EXECUTE SUCCESSFUL") == 1
    assert get_db_hub().get_completion(RUN_A) is not None


def test_failed_job_records_the_completion_with_exit_code(monkeypatch) -> None:
    make_run(RUN_A, submitted(RUN_A))
    run_update(monkeypatch, StubScheduler({"42": JobStatus(FAILED, "FAILED", 3)}))

    completion = get_db_hub().get_completion(RUN_A)
    assert completion is not None
    assert completion.final_state is FinalState.EXECUTE_FAILED
    assert (completion.job_id, completion.exit_code) == ("42", 3)


def test_failed_job_does_not_log_execute_failed_twice(monkeypatch) -> None:
    events = submitted(RUN_A) + [
        Event(RUN_A, EventName.EXECUTE, EventState.FAILED, details={"exit_code": 3})
    ]
    make_run(RUN_A, events)
    run_update(monkeypatch, StubScheduler({"42": JobStatus(FAILED, "FAILED", 3)}))

    assert states_of(RUN_A).count("EXECUTE FAILED") == 1
    event = get_db_hub().get_event(RUN_A, EventName.EXECUTE, EventState.FAILED)
    assert event is not None and event.details == {"exit_code": 3}
    completion = get_db_hub().get_completion(RUN_A)
    assert completion is not None
    assert completion.final_state is FinalState.EXECUTE_FAILED


# ---------------------------------------------------------------------------
# Builds that take too long
# ---------------------------------------------------------------------------


def building(run_id: str, hours: float) -> List[Event]:
    started = datetime.now(timezone.utc) - timedelta(hours=hours)
    return [Event(run_id, EventName.BUILD, EventState.STARTED, time_utc=started)]


def test_build_past_the_timeout_fails(monkeypatch, make_config) -> None:
    make_config({"OTHCTL_BUILD_TIMEOUT": "2h"})
    make_run(RUN_A, building(RUN_A, 3))
    run_update(monkeypatch, StubScheduler({}))

    event = get_db_hub().get_event(RUN_A, EventName.BUILD, EventState.FAILED)
    assert event is not None and event.details == {"reason": "TIMEOUT"}
    completion = get_db_hub().get_completion(RUN_A)
    assert completion is not None
    assert completion.final_state is FinalState.BUILD_FAILED


def test_build_within_the_timeout_is_left_alone(monkeypatch, make_config) -> None:
    make_config({"OTHCTL_BUILD_TIMEOUT": "2h"})
    make_run(RUN_A, building(RUN_A, 1))
    run_update(monkeypatch, StubScheduler({}))

    assert states_of(RUN_A) == ["BUILD STARTED"]
    assert get_db_hub().get_completion(RUN_A) is None


def test_build_timeout_defaults_to_twelve_hours(monkeypatch) -> None:
    make_run(RUN_A, building(RUN_A, 11))
    make_run(RUN_B, building(RUN_B, 13))
    run_update(monkeypatch, StubScheduler({}))

    assert states_of(RUN_A) == ["BUILD STARTED"]
    assert states_of(RUN_B) == ["BUILD STARTED", "BUILD FAILED"]


# ---------------------------------------------------------------------------
# The time the job ended
# ---------------------------------------------------------------------------

ENDED = datetime(2026, 12, 18, 10, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "status, name, state",
    [
        (JobStatus(JobState.COMPLETED, "COMPLETED", 0, ENDED), "EXECUTE", "SUCCESSFUL"),
        (JobStatus(FAILED, "FAILED", 1, ENDED), "EXECUTE", "FAILED"),
    ],
)
def test_the_job_end_time_is_the_time_of_the_event(
    monkeypatch, status, name, state
) -> None:
    make_run(RUN_A, submitted(RUN_A))
    run_update(monkeypatch, StubScheduler({"42": status}))

    event = get_db_hub().get_event(RUN_A, EventName(name), EventState(state))
    assert event is not None and event.time_utc == ENDED
