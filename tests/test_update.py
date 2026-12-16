from argparse import Namespace
from datetime import timedelta
from typing import Dict, List, Optional

import pytest

from oth.cli import update as update_module
from oth.db import Event, EventName, EventState, Run, get_db_hub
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
    "state", [JobState.PENDING, JobState.RUNNING, JobState.COMPLETED, JobState.UNKNOWN]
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
