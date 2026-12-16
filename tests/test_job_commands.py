import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import List

import pytest

from oth.config import OthctlRuntimeConfig
from oth.libraries import job_commands

RUN_ID = "0197c0a2-7d3e-7000-8000-0123456789ab"


# ---------------------------------------------------------------------------
# Command text
# ---------------------------------------------------------------------------


def test_prefix_loads_the_config_file_in_the_run_archive(make_config) -> None:
    cfg = make_config()
    prefix = job_commands.command_prefix(Path("/a b/run/.oth.ini"), cfg)
    assert prefix.endswith(sys.executable)
    assert str(cfg.harness_dir) in prefix
    assert "OTHCTL_MACHINE=minimal_machine" in prefix
    assert "OTHCTL_USE_CONFIG_FILE=1" in prefix
    # a path with a space is quoted for the shell
    assert "OTHCTL_CONFIG_FILE='/a b/run/.oth.ini'" in prefix
    # every other setting comes from the file
    assert "OTHCTL_DB" not in prefix


def test_job_command_text_has_no_backslashes() -> None:
    # The legacy templates substitute the text with re.sub
    path = "/a b/it's here"
    prefix = job_commands.command_prefix(Path(path, ".oth.ini"))
    commands = [
        prefix,
        job_commands.log_execute_start(RUN_ID, prefix, path),
        job_commands.log_execute_end(RUN_ID, prefix, path),
        job_commands.check_run_command(RUN_ID, prefix, path, path),
        job_commands.resubmit_run_command(prefix, "app", "test", 2),
        job_commands.resubmit_run_command(prefix, "app", "test", 2, path),
    ]
    for command in commands:
        assert "\\" not in command


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize(
    "previous, arguments, exit_code",
    [
        ("true", "0", "0"),
        ("true", "3", "3"),
        # without an argument the status of the previous command is used
        ("true", "", "0"),
        ("(exit 4)", "", "4"),
        ("true", "oops", "oops"),
    ],
)
def test_log_execute_end_function(
    previous: str, arguments: str, exit_code: str
) -> None:
    # printf stands in for the interpreter: it shows the arguments of the event
    function = job_commands.log_execute_end(RUN_ID, "printf '%s\\n'", "/a b/run")
    output = subprocess.check_output(
        ["bash", "-c", f"{previous}\n{function} {arguments}"], universal_newlines=True
    )
    lines: List[str] = output.splitlines()
    assert lines[lines.index("--exit-code") + 1] == exit_code
    assert lines[lines.index("--run-id") + 1] == RUN_ID
    assert lines[lines.index("--path-to-run") + 1] == "/a b/run"


# ---------------------------------------------------------------------------
# Config file
# ---------------------------------------------------------------------------


def test_config_file_holds_the_settings_in_effect(make_config, tmp_path) -> None:
    cfg = make_config(
        {
            "OTHCTL_DB_TF_PATH": "relative.db",
            "OTHCTL_KAFKA_PASSWORD": "secret",
            "OTHCTL_LOG_FILE": "/elsewhere.log",
        }
    )
    cfg.set_config_override("submit_queue", "debug")
    path = job_commands.write_config_file(str(tmp_path / "run"), cfg)

    assert path == tmp_path / "run" / job_commands.CONFIG_FILENAME
    assert stat.S_IMODE(path.stat().st_mode) == 0o400

    # a job loads it back, and gets the same settings
    loaded = OthctlRuntimeConfig(
        environ={"OTHCTL_MACHINE": "minimal_machine"}, config_file=str(path)
    )
    assert loaded.db_tf_path == str(Path("relative.db").absolute())
    assert loaded.kafka_password == "secret"
    assert loaded.path_to_tests == cfg.path_to_tests
    # the settings that locate the file or belong to the job alone are left out
    assert loaded.log_file is None
    assert "log_file" not in path.read_text()


def test_config_file_can_be_written_again(make_config, tmp_path) -> None:
    # the first file is read-only
    job_commands.write_config_file(str(tmp_path))
    path = job_commands.write_config_file(str(tmp_path))
    assert path.is_file()
