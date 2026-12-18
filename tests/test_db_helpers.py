from datetime import datetime, timedelta, timezone
from typing import Optional

import pytest

from oth.db import (
    Event,
    EventName,
    EventState,
    FinalState,
    job_id,
    run_status,
    run_walltime,
)
from oth.db.helpers import completion_of, final_state_of_run
from oth.db.schema import Completion

RUN_ID = "01800000-0000-7000-8000-000000000001"
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def event(name: EventName, state: EventState, seconds: int = 0, **details) -> Event:
    return Event(RUN_ID, name, state, T0 + timedelta(seconds=seconds), details or None)


# ---------------------------------------------------------------------------
# Run status
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name,state,label,finished",
    [
        (EventName.BUILD, EventState.STARTED, "BUILDING", False),
        (EventName.BUILD, EventState.SUCCESSFUL, "BUILT", False),
        (EventName.SUBMIT, EventState.STARTED, "SUBMITTING", False),
        (EventName.SUBMIT, EventState.SUCCESSFUL, "SUBMITTED", False),
        (EventName.EXECUTE, EventState.STARTED, "EXECUTING", False),
        (EventName.EXECUTE, EventState.SUCCESSFUL, "EXECUTED", False),
        (EventName.CHECK, EventState.STARTED, "CHECKING", False),
        (EventName.CHECK, EventState.SUCCESSFUL, "SUCCESSFUL", True),
        (EventName.BUILD, EventState.FAILED, "BUILD_FAILED", True),
    ],
)
def test_status_label_and_finished_flag_of_an_event(
    name: EventName, state: EventState, label: str, finished: bool
) -> None:
    assert run_status([event(name, state)]) == (label, finished)


def test_run_status_without_events() -> None:
    assert run_status([]) == ("CREATED", False)


def test_the_latest_event_gives_the_status_of_a_run_that_is_not_finished() -> None:
    events = [
        event(EventName.BUILD, EventState.STARTED),
        event(EventName.BUILD, EventState.SUCCESSFUL, 1),
        event(EventName.SUBMIT, EventState.STARTED, 2),
    ]
    assert run_status(events) == ("SUBMITTING", False)


def test_the_check_decides_over_an_earlier_failure() -> None:
    failed = event(EventName.EXECUTE, EventState.FAILED)
    checked = event(EventName.CHECK, EventState.SUCCESSFUL, 1)
    assert run_status([failed, checked]) == ("SUCCESSFUL", True)


def test_completion_decides_the_status() -> None:
    started = event(EventName.EXECUTE, EventState.STARTED)
    completion = Completion(RUN_ID, FinalState.CHECK_FAILED)
    assert run_status([started], completion) == ("CHECK_FAILED", True)


# ---------------------------------------------------------------------------
# Run time
# ---------------------------------------------------------------------------


NOW = T0 + timedelta(seconds=100)


def test_run_walltime_is_none_before_the_execute_starts() -> None:
    assert run_walltime([], NOW) is None
    assert run_walltime([event(EventName.BUILD, EventState.STARTED)], NOW) is None


def test_run_walltime_of_a_running_test_is_up_to_now() -> None:
    events = [event(EventName.EXECUTE, EventState.STARTED, 10)]
    assert run_walltime(events, NOW) == timedelta(seconds=90)


def test_run_walltime_ends_with_the_check() -> None:
    events = [
        event(EventName.EXECUTE, EventState.STARTED, 10),
        event(EventName.EXECUTE, EventState.SUCCESSFUL, 30),
        event(EventName.CHECK, EventState.STARTED, 31),
        event(EventName.CHECK, EventState.SUCCESSFUL, 40),
    ]
    assert run_walltime(events, NOW) == timedelta(seconds=30)


def test_run_walltime_execute_end_used_when_complete() -> None:
    events = [
        event(EventName.EXECUTE, EventState.STARTED, 10),
        event(EventName.EXECUTE, EventState.SUCCESSFUL, 30),
    ]
    assert run_walltime(events, NOW, completed=True) == timedelta(seconds=20)


# ---------------------------------------------------------------------------
# Job id and final state
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "details,expected",
    [(None, None), ({}, None), ({"job_id": 123}, "123"), ({"job_id": "123"}, "123")],
)
def test_job_id_comes_from_successful_submit(
    details: Optional[dict], expected: Optional[str]
) -> None:
    events = [
        Event(RUN_ID, EventName.SUBMIT, EventState.STARTED, details={"job_id": "x"}),
        Event(RUN_ID, EventName.SUBMIT, EventState.SUCCESSFUL, details=details),
        Event(
            RUN_ID, EventName.EXECUTE, EventState.SUCCESSFUL, details={"job_id": "x"}
        ),
    ]
    assert job_id(events) == expected


@pytest.mark.parametrize(
    "name,state,expected",
    [
        (EventName.BUILD, EventState.FAILED, FinalState.BUILD_FAILED),
        (EventName.SUBMIT, EventState.FAILED, FinalState.SUBMIT_FAILED),
        (EventName.EXECUTE, EventState.FAILED, None),
        (EventName.CHECK, EventState.FAILED, FinalState.CHECK_FAILED),
        (EventName.CHECK, EventState.SUCCESSFUL, FinalState.SUCCESSFUL),
        (EventName.EXECUTE, EventState.SUCCESSFUL, None),
        (EventName.BUILD, EventState.STARTED, None),
    ],
)
def test_final_state_of_run(
    name: EventName, state: EventState, expected: Optional[FinalState]
) -> None:
    assert final_state_of_run(event(name, state)) is expected


# ---------------------------------------------------------------------------
# Completions
# ---------------------------------------------------------------------------


def test_completion_takes_job_id_from_submit_and_exit_code_from_the_event() -> None:
    submit = event(EventName.SUBMIT, EventState.SUCCESSFUL, job_id=42)
    failed = event(EventName.EXECUTE, EventState.FAILED, 5, exit_code=3)
    completion = completion_of(failed, FinalState.EXECUTE_FAILED, submit)
    assert completion.final_state is FinalState.EXECUTE_FAILED
    assert (completion.job_id, completion.exit_code) == ("42", 3)
    assert completion.time_utc == failed.time_utc


def test_completion_without_a_submit_or_an_exit_code() -> None:
    # the event job records no exit code when it is not a number
    failed = event(EventName.EXECUTE, EventState.FAILED, exit_code=None)
    completion = completion_of(failed, FinalState.EXECUTE_FAILED)
    assert (completion.job_id, completion.exit_code) == (None, None)
