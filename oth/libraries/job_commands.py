"""The shell text that lets a batch job run the harness's job commands.

A job has to find the same interpreter, the same ``oth`` package and the same
databases as the harness that submitted it. It needs nothing else from the
harness: the run's scheduler and paths are in the database. So the config file
is turned off and the settings that the job commands use are spelled out, because
they may have come from the environment or an override and not from the file.
Nothing depends on what the scheduler exports to the job. The text contains no
backslashes, because the legacy templates substitute it with ``re.sub``.
"""

import shlex
import sys
from pathlib import Path
from typing import Dict, Optional

from oth.config import OthctlRuntimeConfig, get_config


def _absolute(path: Optional[str]) -> Optional[str]:
    return None if path is None else str(Path(path).absolute())


def command_prefix(cfg: Optional[OthctlRuntimeConfig] = None) -> str:
    """Environment assignments and the interpreter, ready for ``-m module``."""
    cfg = cfg or get_config()
    settings: Dict[str, Optional[str]] = {
        # The job does not read a config file, so it cannot pick up another one
        "OTHCTL_USE_CONFIG_FILE": "0",
        "OTHCTL_DB_SQLITE_ENABLE": str(cfg.db_sqlite_enable),
        "OTHCTL_DB_SQLITE_PATH": _absolute(cfg.db_sqlite_path),
        "OTHCTL_DB_TF_ENABLE": str(cfg.db_tf_enable),
        "OTHCTL_DB_TF_PATH": _absolute(cfg.db_tf_path),
        "OTHCTL_DB_TF_SQLITE_ARCHIVE_ENABLE": str(cfg.db_tf_sqlite_archive_enable),
        "OTHCTL_DB_TF_SQLITE_ARCHIVE_WHEN": str(cfg.db_tf_sqlite_archive_when),
        # The job logs like the harness. Its log file is the run's own.
        "OTHCTL_LOG_LEVEL": cfg.log_level,
        "OTHCTL_CONSOLE_LOG_LEVEL": cfg.console_log_level,
        "OTHCTL_FILE_LOG_LEVEL": cfg.file_log_level,
    }
    # A disabled backend has no path, and unset levels fall back to the defaults
    settings = {name: value for name, value in settings.items() if value is not None}
    parts = [
        # The harness directory holds the oth package; keep any existing path
        f"PYTHONPATH={shlex.quote(str(cfg.harness_dir))}${{PYTHONPATH:+:$PYTHONPATH}}"
    ]
    parts += [f"{name}={shlex.quote(str(value))}" for name, value in settings.items()]
    parts.append(shlex.quote(sys.executable))
    return " ".join(parts)


def event_command(
    run_id: str,
    name: str,
    state: str,
    prefix: str,
    path_to_run: str,
) -> str:
    """The command that logs an event and writes its file to the run archive."""
    command = f"{prefix} -m oth.job.event --run-id {run_id} --name {name} --state {state}"
    return command + _run_archive_option(path_to_run)


def _run_archive_option(path_to_run: str) -> str:
    return f" --path-to-run {shlex.quote(path_to_run)}"


def log_execute_start(run_id: str, prefix: str, path_to_run: str) -> str:
    return event_command(run_id, "EXECUTE", "STARTED", prefix, path_to_run)


def log_execute_end(run_id: str, prefix: str, path_to_run: str) -> str:
    """A bash function that logs the end of the execution, followed by a call to
    it, so that the template supplies the exit code: ``{{ log_execute_end }} $rc``.

    The state follows the exit code. Without an argument the exit status of the
    previous command is used, which is saved before the function is defined
    because defining it resets ``$?``. A code that is not a number is a failure.
    """
    return "\n".join(
        [
            "__log_execute_previous_status=$?",
            "__log_execute_end() {",
            """    local rc="${1:-$__log_execute_previous_status}" state=COMPLETED details='{"exit_code": null}'""",
            '    case "$rc" in',
            "        *[!0-9]*) state=FAILED ;;",
            """        *) details='{"exit_code": '"$rc"'}'; [ "$rc" -eq 0 ] || state=FAILED ;;""",
            "    esac",
            f"    {prefix} -m oth.job.event --run-id {run_id} --name EXECUTE"
            f""" --state "$state" --details "$details"{_run_archive_option(path_to_run)}"""
            " || true",
            "}",
            "__log_execute_end",
        ]
    )


def check_run_command(
    run_id: str, prefix: str, path_to_test: str, path_to_run: str
) -> str:
    return (
        f"{prefix} -m oth.job.check --run-id {run_id}"
        f" --path-to-test {shlex.quote(path_to_test)}"
        f" --path-to-run {shlex.quote(path_to_run)}"
    )
