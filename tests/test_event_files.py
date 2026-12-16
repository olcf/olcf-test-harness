import json
from pathlib import Path

import pytest

from oth.db import Event, EventName, EventState, Run
from oth.libraries import event_files


@pytest.fixture(autouse=True)
def reset_state():
    event_files._runs.clear()
    yield
    event_files._runs.clear()


def make_run(tmp_path: Path) -> Run:
    return Run(
        "app", "test", "/src", tmp_path / "run", "/build", "user", "host", "machine"
    )


def read(tmp_path: Path, name: str) -> dict:
    return json.loads((tmp_path / "run" / "events" / name).read_text())


# ---------------------------------------------------------------------------
# What an event file holds
# ---------------------------------------------------------------------------


def test_event_file_holds_the_run_and_the_event(tmp_path: Path) -> None:
    run = make_run(tmp_path)
    event_files.remember_run(run)
    failed = Event(
        run.run_id, EventName.BUILD, EventState.FAILED, details={"exit_code": 2}
    )
    event_files.write_event_file(failed, run.path_to_run)

    names = sorted(p.name for p in (tmp_path / "run" / "events").iterdir())
    assert names == ["BUILD_FAILED.json"]
    assert read(tmp_path, "BUILD_FAILED.json") == {
        "run": run.as_dict(),
        "event": failed.as_dict(),
    }


def test_a_process_that_did_not_create_the_run_reads_it_from_the_files(
    tmp_path: Path,
) -> None:
    run = make_run(tmp_path)
    event_files.remember_run(run)
    event_files.write_event_file(
        Event(run.run_id, EventName.BUILD, EventState.STARTED), run.path_to_run
    )

    event_files._runs.clear()  # another process
    event = Event(run.run_id, EventName.EXECUTE, EventState.STARTED)
    event_files.write_event_file(event, run.path_to_run)
    assert read(tmp_path, "EXECUTE_STARTED.json") == {
        "run": run.as_dict(),
        "event": event.as_dict(),
    }


def test_the_run_is_null_when_nothing_knows_it(tmp_path: Path) -> None:
    run = make_run(tmp_path)
    event = Event(run.run_id, EventName.BUILD, EventState.STARTED)
    event_files.write_event_file(event, run.path_to_run)
    assert read(tmp_path, "BUILD_STARTED.json") == {
        "run": None,
        "event": event.as_dict(),
    }


# ---------------------------------------------------------------------------
# Existing files and failures
# ---------------------------------------------------------------------------


def test_a_second_event_with_the_same_name_and_state_keeps_the_first(
    tmp_path: Path,
) -> None:
    run = make_run(tmp_path)
    first = Event(run.run_id, EventName.BUILD, EventState.STARTED, details={"n": 1})
    event_files.write_event_file(first, run.path_to_run)
    event_files.write_event_file(
        Event(run.run_id, EventName.BUILD, EventState.STARTED, details={"n": 2}),
        run.path_to_run,
    )
    assert read(tmp_path, "BUILD_STARTED.json")["event"] == first.as_dict()


def test_a_failed_write_is_logged_and_does_not_raise(tmp_path: Path, caplog) -> None:
    run = make_run(tmp_path)
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "events").write_text("in the way")
    event_files.write_event_file(
        Event(run.run_id, EventName.BUILD, EventState.STARTED), run.path_to_run
    )
    assert "The event file is not written" in caplog.text
