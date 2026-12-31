from pathlib import Path
from typing import Optional

import pytest

from oth.db import DBHub
from oth.db.schema import (
    Completion,
    DatabaseBackend,
    Event,
    EventName,
    EventState,
    FinalState,
    Metrics,
    Run,
)
from oth.db.sqlite import SQLiteDatabase
from oth.db.text_file import TextFileDatabase


@pytest.fixture
def both(tmp_path: Path, make_config) -> None:
    """The text file database, which is the default, and SQLite."""
    make_config(
        {
            "OTHCTL_DB_SQLITE_ENABLE": "1",
            "OTHCTL_DB_SQLITE_PATH": str(tmp_path / "oth.sqlite"),
        }
    )


class FailingBackend(DatabaseBackend):
    def __init__(self, error: Exception):
        self.error = error

    def log_run(self, run: Run) -> None:
        raise self.error

    def log_event(
        self,
        event: Event,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        raise self.error

    def log_metrics(
        self,
        metrics: Metrics,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        raise self.error

    def log_completion(
        self,
        completion: Completion,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        raise self.error


def as_dict(record) -> dict:
    assert record is not None
    return record.as_dict()


def make_run(**kwargs) -> Run:
    return Run(
        "app", "test", "/src", "/run", "/build", "user", "host", "machine", **kwargs
    )


# ---------------------------------------------------------------------------
# Backends
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "settings, expected",
    [
        ({}, [TextFileDatabase]),
        (
            {"OTHCTL_DB_TF_ENABLE": "0", "OTHCTL_DB_SQLITE_ENABLE": "1"},
            [SQLiteDatabase],
        ),
        # reads use the first backend that has the record, so the text file goes first
        ({"OTHCTL_DB_SQLITE_ENABLE": "1"}, [TextFileDatabase, SQLiteDatabase]),
    ],
)
def test_backends_follow_the_config(make_config, tmp_path, settings, expected) -> None:
    make_config({"OTHCTL_DB_SQLITE_PATH": str(tmp_path / "a.sqlite"), **settings})
    assert [type(b) for b in DBHub().db_backends] == expected


# ---------------------------------------------------------------------------
# Writes
# ---------------------------------------------------------------------------


def test_records_reach_every_backend(both) -> None:
    hub = DBHub()
    run = make_run()
    event = Event(run.run_id, EventName.BUILD, EventState.STARTED)
    metrics = Metrics(run.run_id, {"a": 1})
    hub.log_run(run)
    hub.log_event(event)
    hub.log_metrics(metrics)

    assert len(hub.db_backends) == 2
    for backend in hub.db_backends:
        assert as_dict(backend.get_run(run.run_id)) == run.as_dict()
        assert [e.as_dict() for e in backend.get_events(run.run_id)] == [
            event.as_dict()
        ]
        assert as_dict(backend.get_metrics(run.run_id)) == metrics.as_dict()


def test_failing_backend_does_not_stop_the_others(caplog) -> None:
    hub = DBHub()
    hub.db_backends.insert(0, FailingBackend(OSError("disk on fire")))
    run = make_run()

    hub.log_run(run)

    assert "FailingBackend: failed to write to 'runs': disk on fire" in caplog.text
    assert as_dict(hub.get_run(run.run_id)) == run.as_dict()


def test_unexpected_write_error_propagates() -> None:
    hub = DBHub()
    hub.db_backends.insert(0, FailingBackend(RuntimeError("boom")))
    with pytest.raises(RuntimeError, match="boom"):
        hub.log_run(make_run())


def test_duplicate_record_is_logged_and_not_raised(caplog) -> None:
    hub = DBHub()
    run = make_run()
    hub.log_run(run)
    hub.log_run(run)
    assert "duplicate record in 'runs'" in caplog.text


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------


def test_run_reads_prefer_text_file_and_fall_back_to_sqlite(both) -> None:
    hub = DBHub()
    text_file, sqlite = hub.db_backends
    sqlite_run = make_run(run_id="01800000-0000-7000-8000-000000000001")
    sqlite.log_run(sqlite_run)
    assert as_dict(hub.get_run(sqlite_run.run_id)) == sqlite_run.as_dict()

    text_run = Run(
        "from-text",
        "test",
        "/src",
        "/run",
        "/build",
        "user",
        "host",
        "machine",
        run_id=sqlite_run.run_id,
    )
    text_file.log_run(text_run)
    stored = hub.get_run(sqlite_run.run_id)
    assert stored is not None and stored.application == "from-text"


def test_filtered_run_query_falls_back_after_a_read_error(
    both, monkeypatch, caplog
) -> None:
    hub = DBHub()
    text_file, sqlite = hub.db_backends
    matching = make_run(time_utc="2026-01-01T01:00:00Z")
    sqlite.log_run(matching)
    sqlite.log_run(Run("other", "test", "/s", "/r", "/b", "u", "h", "m"))

    def fail_query(**kwargs):
        raise OSError("cannot read text files")

    monkeypatch.setattr(text_file, "get_runs", fail_query)
    runs = hub.get_runs(
        start=matching.time_utc, end=matching.time_utc, application="app"
    )
    assert [r.as_dict() for r in runs] == [matching.as_dict()]
    assert (
        "TextFileDatabase: failed to read runs: cannot read text files" in caplog.text
    )


# ---------------------------------------------------------------------------
# Completions
# ---------------------------------------------------------------------------


def test_a_failed_check_logs_the_completion_of_the_run() -> None:
    hub = DBHub()
    run = make_run()
    hub.log_run(run)
    hub.log_event(
        Event(
            run.run_id, EventName.SUBMIT, EventState.SUCCESSFUL, details={"job_id": 7}
        )
    )
    hub.log_event(Event(run.run_id, EventName.BUILD, EventState.STARTED))
    assert hub.get_completion(run.run_id) is None

    hub.log_event(
        Event(run.run_id, EventName.CHECK, EventState.FAILED, details={"exit_code": 3})
    )
    completion = hub.get_completion(run.run_id)
    assert completion is not None
    assert completion.final_state is FinalState.CHECK_FAILED
    assert (completion.job_id, completion.exit_code) == ("7", 3)
