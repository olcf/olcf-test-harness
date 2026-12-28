"""The commands that run inside a batch job: logging an event and checking a run."""

import argparse
from pathlib import Path
from typing import List, Optional

import pytest

from oth.db import EventName, EventState, Run, get_db_hub
from oth.job import check as check_job
from oth.job import event as event_job
from oth.job import resubmit as resubmit_job
from oth.libraries.check_run import check_run, parse_metrics

RUN_ID = "0197c0a2-7d3e-7000-8000-0123456789ab"


@pytest.fixture
def job_environment(monkeypatch, tmp_path) -> None:
    """The environment that the command prefix gives a job."""
    for name, value in {
        "OTHCTL_USE_CONFIG_FILE": "0",
        "OTHCTL_DB_TF_PATH": str(tmp_path / "tf"),
    }.items():
        monkeypatch.setenv(name, value)


def make_run(
    tmp_path: Path,
    check_script: str,
    metrics: str = "",
    archive_root: Optional[Path] = None,
) -> Run:
    app_dir = tmp_path / "tests" / "app"
    scripts = app_dir / "test" / "Scripts"
    archive_app = (archive_root / "app") if archive_root else app_dir
    run_dir = archive_app / "test" / "Run_Archive" / RUN_ID
    (run_dir / "LogFiles").mkdir(parents=True)
    scripts.mkdir(parents=True)
    (scripts / "rgt_test_input.ini").write_text(
        "[Replacements]\n"
        "batch_filename = run.sh\nbuild_cmd = build.sh\ncheck_cmd = check.sh\n"
        "job_name = j\nnodes = 1\nreport_cmd = report.sh\n"
    )
    for name, body in (("check.sh", check_script), ("report.sh", "touch reported")):
        script = scripts / name
        script.write_text(f"#!/bin/sh\n{body}\n")
        script.chmod(0o755)
    if metrics:
        (run_dir / "metrics.txt").write_text(metrics)
    run = Run(
        "app",
        "test",
        app_dir / "test",
        run_dir,
        "/build",
        "user",
        "host",
        "machine",
        run_id=RUN_ID,
    )
    get_db_hub().log_run(run)
    return run


def event_states(name: EventName) -> List[EventState]:
    events = get_db_hub().get_events(RUN_ID)
    return [e.state for e in events if e.name is name]


# ---------------------------------------------------------------------------
# The event job
# ---------------------------------------------------------------------------


def test_event_is_logged_to_the_database_and_the_run_archive(
    job_environment, tmp_path
) -> None:
    run_dir = make_run(tmp_path, "exit 0").path_to_run
    status = event_job.main(
        [
            "--run-id",
            RUN_ID,
            "--name",
            "EXECUTE",
            "--exit-code",
            "3",
            "--path-to-run",
            str(run_dir),
        ]
    )
    assert status == 0
    event = get_db_hub().get_event(RUN_ID, EventName.EXECUTE, EventState.FAILED)
    assert event is not None and event.details == {"exit_code": 3}
    assert (run_dir / "events" / "EXECUTE_FAILED.json").is_file()
    completion = get_db_hub().get_completion(RUN_ID)
    assert completion is None  # a failed execution should not complete a job


@pytest.mark.parametrize(
    "text, state, details",
    [
        ("0", EventState.SUCCESSFUL, {"exit_code": 0}),
        ("3", EventState.FAILED, {"exit_code": 3}),
        ("oops", EventState.FAILED, {"exit_code": None}),
    ],
)
def test_exit_code_decides_the_state_of_the_event(text, state, details) -> None:
    assert event_job.exit_code_event(text) == (state, details)


# ---------------------------------------------------------------------------
# The check job
# ---------------------------------------------------------------------------


def check_arguments(run: Run) -> List[str]:
    return [
        "--run-id",
        RUN_ID,
        "--path-to-test",
        str(run.path_to_test),
        "--path-to-run",
        str(run.path_to_run),
    ]


def test_check_passes_and_logs_events_and_metrics(job_environment, tmp_path) -> None:
    run = make_run(
        tmp_path, "exit 0", "# a comment\nspeed = 2.5\nnodes used=4\nnote = ok\n"
    )
    assert check_job.main(check_arguments(run)) == 0
    assert event_states(EventName.CHECK) == [EventState.STARTED, EventState.SUCCESSFUL]
    assert (run.path_to_run / "output_check.txt").is_file()
    assert (run.path_to_run / "output_report.txt").is_file()
    assert (run.path_to_run / "events" / "CHECK_SUCCESSFUL.json").is_file()
    metrics = get_db_hub().get_metrics(RUN_ID)
    assert metrics is not None
    assert metrics.metrics == {"speed": 2.5, "nodes_used": 4, "note": "ok"}


def test_check_finds_a_run_archive_outside_the_tests(tmp_path) -> None:
    archive_root = tmp_path / "archives"
    run = make_run(tmp_path, "exit 0", archive_root=archive_root)
    assert check_run(RUN_ID, run.path_to_test, run.path_to_run) == 0
    assert (run.path_to_run / "output_check.txt").is_file()
    assert (run.path_to_run / "LogFiles" / "application_logfile.txt").is_file()
    assert not (tmp_path / "tests" / "app" / "test" / "Run_Archive").exists()


def test_check_failure_is_logged(tmp_path) -> None:
    run = make_run(tmp_path, "exit 5")
    assert check_run(RUN_ID, run.path_to_test, run.path_to_run) == 5
    assert event_states(EventName.CHECK) == [EventState.STARTED, EventState.FAILED]
    assert get_db_hub().get_metrics(RUN_ID) is None


def test_parse_metrics_skips_bad_lines(tmp_path) -> None:
    path = tmp_path / "metrics.txt"
    path.write_text("a = 1\n= 2\nb =\nc = 1 = 2\nd = text\n")
    assert parse_metrics(path) == {"a": 1, "d": "text"}
    assert parse_metrics(tmp_path / "missing.txt") == {}


# ---------------------------------------------------------------------------
# The resubmit job
# ---------------------------------------------------------------------------


@pytest.fixture
def resubmits(job_environment, monkeypatch) -> List[dict]:
    """The settings that a run needs, and a run_test that records its calls."""
    monkeypatch.setenv("OTHCTL_PATH_TO_TESTS", "/tests")
    monkeypatch.setenv("OTHCTL_SCHEDULER_TYPE", "slurm")
    calls: List[dict] = []

    def run_test(
        application: str, test: str, max_resubmit: int, reuse_build_from=None
    ) -> int:
        calls.append(
            {
                "application": application,
                "test": test,
                "max": max_resubmit,
                "build": reuse_build_from,
            }
        )
        return 0

    monkeypatch.setattr(resubmit_job, "run_test", run_test)
    return calls


def resubmit(*extra: str, count: str = "3") -> int:
    return resubmit_job.main(
        ["--application", "app", "--test", "t", "--max-resubmit", count, *extra]
    )


@pytest.mark.parametrize("text, count", [("0", 0), ("3", 3), ("-1", -1)])
def test_max_resubmit_accepts_a_count_or_no_limit(text: str, count: int) -> None:
    assert resubmit_job.max_resubmit(text) == count


@pytest.mark.parametrize("text", ["-2", "many", ""])
def test_max_resubmit_rejects_other_values(text: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        resubmit_job.max_resubmit(text)


def test_no_resubmit_does_nothing(resubmits: List[dict], capsys) -> None:
    assert resubmit(count="0") == 0
    assert resubmits == []
    assert "No resubmit" in capsys.readouterr().out


@pytest.mark.parametrize("count, remaining", [("3", 2), ("1", 0), ("-1", -1)])
def test_the_new_run_is_given_one_less_resubmission(
    resubmits: List[dict], count: str, remaining: int
) -> None:
    assert resubmit(count=count) == 0
    assert resubmits == [
        {"application": "app", "test": "t", "max": remaining, "build": None}
    ]


def test_the_new_run_can_reuse_a_build(resubmits: List[dict], tmp_path) -> None:
    build = tmp_path / "build"
    build.mkdir()
    assert resubmit("--path-to-build", str(build)) == 0
    assert len(resubmits) == 1
    assert resubmits[0]["build"] == str(build)


def test_a_missing_build_directory_stops_the_resubmit(
    resubmits: List[dict], tmp_path
) -> None:
    assert resubmit("--path-to-build", str(tmp_path / "missing")) == 1
    assert resubmits == []


# ---------------------------------------------------------------------------
# Both
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("module", [event_job, check_job])
def test_run_id_must_be_a_uuid(module) -> None:
    arguments = ["--run-id", "not-a-uuid"]
    if module is event_job:
        arguments += ["--name", "EXECUTE", "--state", "STARTED"]
    with pytest.raises(SystemExit) as exit_info:
        module.main(arguments)
    assert exit_info.value.code == 2
