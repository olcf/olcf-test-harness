import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

import pytest

from oth.db.schema import (
    Completion,
    DatabaseDuplicateRecordError,
    DatabaseRunNotFoundError,
    Event,
    EventName,
    EventState,
    FinalState,
    Metrics,
    Run,
)
from oth.db.sqlite import SQLiteDatabase


@pytest.fixture
def db(tmp_path: Path, make_config) -> SQLiteDatabase:
    make_config(
        {
            "OTHCTL_DB_SQLITE_ENABLE": "1",
            "OTHCTL_DB_SQLITE_PATH": str(tmp_path / "sub" / "oth.sqlite"),
        }
    )
    return SQLiteDatabase()


@pytest.fixture
def run(db: SQLiteDatabase) -> Run:
    r = Run("app", "test", "/src", "/run", "/build", "user", "host", "machine")
    db.log_run(r)
    return r


def record_dict(record):
    assert record is not None
    return record.as_dict()


def record_dicts(records):
    return [record.as_dict() for record in records]


def rows(db: SQLiteDatabase, sql: str, *args) -> List[Tuple]:
    conn = sqlite3.connect(str(db.path))
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def event(run: Run, name: EventName, state: EventState, at: str) -> Event:
    return Event(run.run_id, name, state, at)


def stored_event(db: SQLiteDatabase, run: Run, name: EventName) -> Tuple[str, str]:
    # The view formats the integer microseconds as RFC 3339
    state, time_utc = rows(
        db,
        "SELECT state, time_utc FROM v_events WHERE run_id = ? AND name = ?",
        str(run.run_id),
        name.value,
    )[0]
    assert isinstance(state, str)
    assert isinstance(time_utc, str)
    return state, time_utc


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------


def test_creates_parent_directory_and_schema(db: SQLiteDatabase) -> None:
    assert db.path.is_file()
    tables = {
        r[0] for r in rows(db, "SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {"runs", "events", "metrics", "completions"} <= tables
    assert rows(db, "PRAGMA user_version")[0][0] == SQLiteDatabase.SQLITE_SCHEMA_VERSION


def test_reopening_keeps_existing_data(
    db: SQLiteDatabase, run: Run, make_config
) -> None:
    SQLiteDatabase()
    assert len(rows(db, "SELECT * FROM runs")) == 1


def test_schema_version_mismatch(tmp_path: Path, make_config) -> None:
    path = tmp_path / "old.sqlite"
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA user_version = 999")
    conn.close()
    make_config({"OTHCTL_DB_SQLITE_ENABLE": "1", "OTHCTL_DB_SQLITE_PATH": str(path)})
    with pytest.raises(ValueError, match="999"):
        SQLiteDatabase()


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------


def test_log_run(db: SQLiteDatabase, run: Run) -> None:
    assert rows(db, "SELECT * FROM v_runs") == [
        (
            str(run.run_id),
            run.as_dict()["time_utc"],
            "app",
            "test",
            None,
            "/src",
            "/run",
            "/build",
            "user",
            "host",
            "machine",
            None,
            None,
        )
    ]


def test_get_run_round_trip(db: SQLiteDatabase, run: Run) -> None:
    assert record_dict(db.get_run(run.run_id)) == run.as_dict()
    assert record_dict(db.get_run(str(run.run_id))) == run.as_dict()
    assert db.get_run("00000000-0000-0000-0000-000000000000") is None


def test_optional_run_fields_round_trip(db: SQLiteDatabase) -> None:
    run = Run(
        "app",
        "test",
        "/t",
        "/r",
        "/b",
        "u",
        "h",
        "m",
        run_tag="tag",
        scheduler="slurm",
        scheduler_account="acct",
    )
    db.log_run(run)
    assert record_dict(db.get_run(run.run_id)) == run.as_dict()
    assert record_dict(db.get_runs()[0]) == run.as_dict()


def test_get_runs_filters_and_orders(db: SQLiteDatabase) -> None:
    older = Run(
        "app",
        "one",
        "/src",
        "/run",
        "/build",
        "user",
        "host",
        "machine",
        time_utc="2026-01-01T00:00:00Z",
    )
    newest = Run(
        "app",
        "two",
        "/src",
        "/run",
        "/build",
        "user",
        "host",
        "machine",
        time_utc="2026-01-03T00:00:00Z",
    )
    middle = Run(
        "other",
        "one",
        "/src",
        "/run",
        "/build",
        "user",
        "host",
        "machine",
        time_utc="2026-01-02T00:00:00Z",
    )
    for item in (older, newest, middle):
        db.log_run(item)

    assert record_dicts(db.get_runs()) == record_dicts([newest, middle, older])
    assert record_dicts(db.get_runs(application="app")) == record_dicts([newest, older])
    assert record_dicts(db.get_runs(test="one")) == record_dicts([middle, older])
    assert record_dicts(db.get_runs(start=middle.time_utc)) == record_dicts(
        [newest, middle]
    )
    assert record_dicts(db.get_runs(end=middle.time_utc)) == record_dicts(
        [middle, older]
    )
    assert record_dicts(
        db.get_runs(
            start=older.time_utc,
            end=middle.time_utc,
            application="app",
            test="one",
        )
    ) == record_dicts([older])
    assert db.get_runs(application="missing") == []


def test_naive_bound_rejected(db: SQLiteDatabase) -> None:
    with pytest.raises(ValueError):
        db.get_runs(start=datetime(2026, 1, 1))  # noqa: DTZ001


def test_duplicate_run_keeps_original_record_and_scheduler(
    db: SQLiteDatabase, run: Run
) -> None:
    other = Run(
        "other",
        "replacement",
        "/other",
        "/other-run",
        "/build",
        "user",
        "host",
        "machine",
        run_id=run.run_id,
        scheduler="new-scheduler",
    )
    with pytest.raises(DatabaseDuplicateRecordError):
        db.log_run(other)
    assert record_dict(db.get_run(run.run_id)) == run.as_dict()


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


def test_get_events_returns_all_states_in_event_order(
    db: SQLiteDatabase, run: Run
) -> None:
    completed = event(
        run, EventName.BUILD, EventState.SUCCESSFUL, "2026-01-01T00:00:02Z"
    )
    submit = event(run, EventName.SUBMIT, EventState.STARTED, "2026-01-01T00:00:03Z")
    started = Event(
        run.run_id,
        EventName.BUILD,
        EventState.STARTED,
        "2026-01-01T00:00:01Z",
        details={"compiler": "cc"},
    )
    for item in (completed, submit, started):
        db.log_event(item)

    assert record_dicts(db.get_events(str(run.run_id))) == record_dicts(
        [started, completed, submit]
    )
    assert (
        record_dict(db.get_event(run.run_id, "BUILD", "STARTED")) == started.as_dict()
    )
    assert db.get_event(run.run_id, EventName.BUILD, EventState.FAILED) is None
    assert db.get_events("00000000-0000-0000-0000-000000000000") == []


def test_event_ordering_uses_microseconds(db: SQLiteDatabase, run: Run) -> None:
    started = event(run, EventName.BUILD, EventState.STARTED, "2026-01-01T00:00:00.1Z")
    completed = event(
        run, EventName.BUILD, EventState.SUCCESSFUL, "2026-01-01T00:00:00.100001Z"
    )
    db.log_event(completed)
    db.log_event(started)
    assert record_dicts(db.get_events(run.run_id)) == record_dicts([started, completed])


def test_events_with_equal_timestamp_use_state_order(
    db: SQLiteDatabase, run: Run
) -> None:
    failed = event(run, EventName.BUILD, EventState.FAILED, "2026-01-01T00:00:05Z")
    completed = event(
        run, EventName.BUILD, EventState.SUCCESSFUL, "2026-01-01T00:00:05Z"
    )
    db.log_event(failed)
    db.log_event(completed)
    assert record_dicts(db.get_events(run.run_id)) == record_dicts([completed, failed])


def test_duplicate_event_is_scoped_to_name_and_state(
    db: SQLiteDatabase, run: Run
) -> None:
    first = event(run, EventName.BUILD, EventState.STARTED, "2026-01-01T00:00:00Z")
    db.log_event(first)
    with pytest.raises(DatabaseDuplicateRecordError):
        db.log_event(
            event(run, EventName.BUILD, EventState.STARTED, "2026-01-01T00:00:01Z")
        )
    assert (
        record_dict(db.get_event(run.run_id, EventName.BUILD, EventState.STARTED))
        == first.as_dict()
    )


def test_event_for_unknown_run(db: SQLiteDatabase) -> None:
    other = Run("a", "t", "/s", "/r", "/build", "user", "host", "machine")
    with pytest.raises(DatabaseRunNotFoundError):
        db.log_event(Event(other.run_id, EventName.BUILD, EventState.STARTED))
    assert rows(db, "SELECT * FROM events") == []


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def test_metrics(db: SQLiteDatabase, run: Run) -> None:
    m = Metrics(run.run_id, {"duration_seconds": 42.7})
    db.log_metrics(m)
    assert rows(db, "SELECT run_id, time_utc, metrics FROM v_metrics") == [
        (str(run.run_id), m.as_dict()["time_utc"], '{"duration_seconds": 42.7}')
    ]


def test_get_metrics_round_trip(db: SQLiteDatabase, run: Run) -> None:
    metrics = Metrics(run.run_id, {"duration_seconds": 42.7}, "2026-01-01T00:00:00Z")
    db.log_metrics(metrics)
    assert record_dict(db.get_metrics(run.run_id)) == metrics.as_dict()
    assert record_dict(db.get_metrics(str(run.run_id))) == metrics.as_dict()
    assert db.get_metrics("00000000-0000-0000-0000-000000000000") is None


def test_duplicate_metrics_leave_original_untouched(
    db: SQLiteDatabase, run: Run
) -> None:
    db.log_metrics(Metrics(run.run_id, {"a": 1}))
    with pytest.raises(DatabaseDuplicateRecordError):
        db.log_metrics(Metrics(run.run_id, {"a": 2}))
    assert rows(db, "SELECT metrics FROM metrics") == [('{"a": 1}',)]


def test_metrics_for_unknown_run(db: SQLiteDatabase) -> None:
    other = Run("a", "t", "/s", "/r", "/build", "user", "host", "machine")
    with pytest.raises(DatabaseRunNotFoundError):
        db.log_metrics(Metrics(other.run_id, {"a": 1}))
    assert rows(db, "SELECT * FROM metrics") == []


# ---------------------------------------------------------------------------
# Completions
# ---------------------------------------------------------------------------


def test_completion_round_trip(db: SQLiteDatabase, run: Run) -> None:
    assert db.get_completion(run.run_id) is None
    completion = Completion(
        run.run_id, FinalState.EXECUTE_FAILED, "2026-01-01T00:00:00Z", "123", 3
    )
    db.log_completion(completion)
    assert record_dict(db.get_completion(str(run.run_id))) == completion.as_dict()


def test_a_run_has_one_completion(db: SQLiteDatabase, run: Run) -> None:
    db.log_completion(Completion(run.run_id, FinalState.SUCCESSFUL))
    with pytest.raises(DatabaseDuplicateRecordError):
        db.log_completion(Completion(run.run_id, FinalState.CHECK_FAILED))
    assert rows(db, "SELECT final_state FROM completions") == [("SUCCESSFUL",)]


def test_save_run_stores_everything_and_can_repeat(db: SQLiteDatabase) -> None:
    run = Run("app", "test", "/src", "/run", "/build", "user", "host", "machine")
    events = [Event(run.run_id, EventName.BUILD, EventState.STARTED)]
    metrics = Metrics(run.run_id, {"a": 1})
    completion = Completion(run.run_id, FinalState.SUCCESSFUL)
    db.save_run(run, events, metrics, completion)
    db.save_run(run, events, metrics, completion)  # harmless the second time

    assert record_dict(db.get_run(run.run_id)) == run.as_dict()
    assert record_dicts(db.get_events(run.run_id)) == record_dicts(events)
    assert record_dict(db.get_metrics(run.run_id)) == metrics.as_dict()
    assert record_dict(db.get_completion(run.run_id)) == completion.as_dict()


# ---------------------------------------------------------------------------
# Storage and queries
# ---------------------------------------------------------------------------


def test_raw_tables_store_compact_values(db: SQLiteDatabase, run: Run) -> None:
    db.log_event(
        event(run, EventName.BUILD, EventState.STARTED, "2026-01-01T00:00:00.000001Z")
    )
    raw_run = rows(db, "SELECT run_id, time_utc FROM runs")[0]
    assert raw_run[0] == run.run_id.bytes
    assert isinstance(raw_run[1], int)
    assert rows(db, "SELECT time_utc FROM events") == [(1767225600000001,)]


def test_failed_write_leaves_no_open_transaction(db: SQLiteDatabase, run: Run) -> None:
    with pytest.raises(DatabaseDuplicateRecordError):
        db.log_run(run)
    # A leaked write lock would make this block until the busy timeout
    db.log_event(
        event(run, EventName.BUILD, EventState.STARTED, "2026-01-01T00:00:00Z")
    )


def _plan(db: SQLiteDatabase, where: str, params: tuple) -> str:
    return " ".join(
        row[3]
        for row in rows(
            db,
            "EXPLAIN QUERY PLAN SELECT run_id FROM runs "
            f"{where} ORDER BY time_utc DESC, run_id DESC LIMIT 5",
            *params,
        )
    )


def test_get_runs_time_query_uses_index_without_sorting(db: SQLiteDatabase) -> None:
    plan = _plan(db, "WHERE time_utc >= ?", (0,))
    assert "idx_runs_time_utc" in plan
    assert "TEMP B-TREE" not in plan


def test_get_runs_application_test_query_uses_index_without_sorting(
    db: SQLiteDatabase,
) -> None:
    plan = _plan(
        db, "WHERE application = ? AND test = ? AND time_utc >= ?", ("a", "t", 0)
    )
    assert "idx_runs_application_test_time_utc" in plan
    assert "TEMP B-TREE" not in plan
