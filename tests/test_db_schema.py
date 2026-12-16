import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from oth.db import schema
from oth.db.schema import (
    Completion,
    Event,
    EventName,
    EventState,
    FinalState,
    Metrics,
    Run,
    sort_events,
    to_utc_datetime,
    to_utc_rfc3339_str,
    uuid7,
)

# ---------------------------------------------------------------------------
# Timestamps
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("2026-11-06T14:30:00Z", datetime(2026, 11, 6, 14, 30, tzinfo=timezone.utc)),
        (
            "2026-11-06T14:30:00+00:00",
            datetime(2026, 11, 6, 14, 30, tzinfo=timezone.utc),
        ),
        (
            "2026-11-06T14:30:00.5Z",
            datetime(2026, 11, 6, 14, 30, 0, 500000, tzinfo=timezone.utc),
        ),
        (
            "2026-11-06T14:30:00.123456+00:00",
            datetime(2026, 11, 6, 14, 30, 0, 123456, tzinfo=timezone.utc),
        ),
    ],
)
def test_timestamp_accepts_utc(text: str, expected: datetime) -> None:
    assert to_utc_datetime(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "2026-11-06T14:30:00",  # no offset
        "2026-11-06T14:30:00+01:00",  # not UTC
        "2026-11-06T14:30:00-00:00",
        "2026-11-06T14:30:00.1234567Z",  # more than six digits
        "2026-11-06 14:30:00Z",
        "yesterday",
        "",
    ],
)
def test_timestamp_rejects_other_input(text: str) -> None:
    with pytest.raises(ValueError):
        to_utc_datetime(text)


def test_timestamp_rejects_naive_datetime() -> None:
    with pytest.raises(ValueError):
        to_utc_datetime(datetime(2026, 11, 6))  # noqa: DTZ001
    with pytest.raises(ValueError):
        to_utc_rfc3339_str(datetime(2026, 11, 6))  # noqa: DTZ001


def test_aware_datetime_is_converted_to_utc() -> None:
    est = timezone(timedelta(hours=-5))
    assert to_utc_datetime(datetime(2026, 11, 6, 9, 30, tzinfo=est)) == datetime(
        2026, 11, 6, 14, 30, tzinfo=timezone.utc
    )


def test_stored_timestamps_are_fixed_width() -> None:
    dt = datetime(2026, 11, 6, 14, 30, tzinfo=timezone.utc)
    assert to_utc_rfc3339_str(dt) == "2026-11-06T14:30:00.000000Z"
    # String order is chronological order
    earlier = to_utc_rfc3339_str(dt)
    later = to_utc_rfc3339_str(dt + timedelta(microseconds=1))
    assert earlier < later


# ---------------------------------------------------------------------------
# UUIDs
# ---------------------------------------------------------------------------


def test_uuid7_is_version_7() -> None:
    u = uuid7()
    assert u.version == 7
    assert u.variant == "specified in RFC 4122"


def test_uuid7_sorts_by_time(monkeypatch) -> None:
    monkeypatch.setattr(schema.time, "time", lambda: 1.0)
    first = uuid7()
    monkeypatch.setattr(schema.time, "time", lambda: 1.125)
    assert uuid7() > first


@pytest.mark.parametrize("seconds", [-1.0, (1 << 48) / 1000 + 1])
def test_uuid7_rejects_out_of_range_time(seconds: float, monkeypatch) -> None:
    monkeypatch.setattr(schema.time, "time", lambda: seconds)
    with pytest.raises(ValueError, match="48 bits"):
        uuid7()


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

VALID_RUN = {
    "application": "a",
    "test": "t",
    "path_to_test": "/s",
    "path_to_run": "/r",
    "path_to_build": "/b",
    "launch_user": "u",
    "launch_host": "h",
    "machine": "m",
}


def test_run_defaults() -> None:
    before = datetime.now(timezone.utc)
    r = Run("app", "test", "src", "run", "/build", "user", "host", "machine")
    assert r.run_id.version == 7
    assert before <= r.time_utc <= datetime.now(timezone.utc)
    assert r.path_to_test.is_absolute()
    assert r.path_to_run.is_absolute()


def test_run_as_dict() -> None:
    r = Run(
        "app",
        "test",
        "/src",
        Path("/run"),
        "/build",
        "user",
        "host",
        "machine",
        run_id="550e8400-e29b-41d4-a716-446655440000",
        time_utc="2026-11-06T14:30:00Z",
        run_tag="tag",
        scheduler="slurm",
        scheduler_account="acct",
    )
    assert r.as_dict() == {
        "run_id": "550e8400-e29b-41d4-a716-446655440000",
        "time_utc": "2026-11-06T14:30:00.000000Z",
        "application": "app",
        "test": "test",
        "run_tag": "tag",
        "path_to_test": "/src",
        "path_to_run": "/run",
        "path_to_build": "/build",
        "launch_user": "user",
        "launch_host": "host",
        "machine": "machine",
        "scheduler": "slurm",
        "scheduler_account": "acct",
    }
    assert json.loads(r.as_json()) == r.as_dict()


def test_run_id_is_normalized() -> None:
    r = Run(
        "a",
        "t",
        "/s",
        "/r",
        "/build",
        "user",
        "host",
        "machine",
        run_id="550E8400-E29B-41D4-A716-446655440000",
    )
    assert r.as_dict()["run_id"] == "550e8400-e29b-41d4-a716-446655440000"


def test_run_id_must_be_a_uuid() -> None:
    with pytest.raises(ValueError):
        Run(**{**VALID_RUN, "run_id": "not-a-uuid"})


LENGTH_LIMITS = {
    "application": schema.MAX_APPLICATION_LENGTH,
    "test": schema.MAX_TEST_LENGTH,
    "path_to_test": schema.MAX_PATH_LENGTH,
    "path_to_run": schema.MAX_PATH_LENGTH,
    "path_to_build": schema.MAX_PATH_LENGTH,
    "launch_user": schema.MAX_USER_LENGTH,
    "launch_host": schema.MAX_HOST_LENGTH,
    "machine": schema.MAX_MACHINE_LENGTH,
    "run_tag": schema.MAX_RUN_TAG_LENGTH,
    "scheduler": schema.MAX_SCHEDULER_LENGTH,
    "scheduler_account": schema.MAX_SCHEDULER_ACCOUNT_LENGTH,
}


@pytest.mark.parametrize("field", LENGTH_LIMITS)
def test_run_fields_accept_their_limit_and_reject_more(field: str) -> None:
    limit = LENGTH_LIMITS[field]

    def run_with(length: int) -> Run:
        # "é" is two bytes, so the limit is counted in characters. A path is made
        # absolute, so it starts with a slash and keeps its length.
        value = "/" + "é" * (length - 1) if field.startswith("path") else "é" * length
        return Run(**{**VALID_RUN, field: value})

    run_with(limit)
    with pytest.raises(ValueError, match="maximum"):
        run_with(limit + 1)


@pytest.mark.parametrize("field", VALID_RUN)
def test_run_requires_every_required_field(field: str) -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        Run(**{**VALID_RUN, field: ""})


def test_empty_optional_run_fields_are_stored_as_none() -> None:
    r = Run(**VALID_RUN, run_tag="", scheduler="", scheduler_account="")
    assert (r.run_tag, r.scheduler, r.scheduler_account) == (None, None, None)


# ---------------------------------------------------------------------------
# Event
# ---------------------------------------------------------------------------


def test_event_as_dict() -> None:
    e = Event(
        "550e8400-e29b-41d4-a716-446655440000",
        EventName.BUILD,
        EventState.STARTED,
        "2026-11-06T14:32:00Z",
    )
    assert e.as_dict() == {
        "run_id": "550e8400-e29b-41d4-a716-446655440000",
        "time_utc": "2026-11-06T14:32:00.000000Z",
        "name": "BUILD",
        "state": "STARTED",
        "details": None,
    }


def test_event_details_must_be_serializable() -> None:
    with pytest.raises(TypeError):
        Event(uuid7(), EventName.BUILD, EventState.FAILED, details={"a": object()})


def test_events_sort_by_time_then_by_their_place_in_a_run() -> None:
    def event(name: EventName, state: EventState, second: int) -> Event:
        return Event(
            uuid7(),
            name,
            state,
            datetime(2026, 1, 1, 0, 0, second, tzinfo=timezone.utc),
        )

    started = event(EventName.BUILD, EventState.STARTED, 1)
    successful = event(EventName.BUILD, EventState.SUCCESSFUL, 1)
    submit = event(EventName.SUBMIT, EventState.STARTED, 1)
    later = event(EventName.BUILD, EventState.STARTED, 2)
    assert sort_events([later, submit, successful, started]) == [
        started,
        successful,
        submit,
        later,
    ]


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def test_metrics_as_dict() -> None:
    m = Metrics(uuid7(), {"a": 1, "b": [1.5, None]}, "2026-11-06T15:00:00Z")
    d = m.as_dict()
    assert d["metrics"] == {"a": 1, "b": [1.5, None]}
    assert d["time_utc"] == "2026-11-06T15:00:00.000000Z"


def test_metrics_must_be_serializable() -> None:
    with pytest.raises(TypeError):
        Metrics(uuid7(), {"a": object()})


# ---------------------------------------------------------------------------
# Completion
# ---------------------------------------------------------------------------


def test_completion_as_dict() -> None:
    c = Completion(
        "550e8400-e29b-41d4-a716-446655440000",
        FinalState.EXECUTE_FAILED,
        "2026-11-06T14:32:00Z",
        job_id="123",
        exit_code=3,
    )
    assert c.as_dict() == {
        "run_id": "550e8400-e29b-41d4-a716-446655440000",
        "time_utc": "2026-11-06T14:32:00.000000Z",
        "final_state": "EXECUTE_FAILED",
        "job_id": "123",
        "exit_code": 3,
    }


def test_completion_job_id_is_limited_and_empty_means_none() -> None:
    run_id = uuid7()
    with pytest.raises(ValueError, match="maximum"):
        Completion(
            run_id, FinalState.SUCCESSFUL, job_id="j" * (schema.MAX_JOB_ID_LENGTH + 1)
        )
    assert Completion(run_id, FinalState.SUCCESSFUL, job_id="").job_id is None
