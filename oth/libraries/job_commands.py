"""The shell text that lets a batch job run the harness's job commands.

A job has to find the same interpreter, the same ``oth`` package and the same
settings as the harness that submitted it. The settings are saved to the run
archive as a config file, ``.oth.ini``, which the job loads, so the text of a
command stays short. The user may export other ``OTHCTL_`` variables in the
job, and they take precedence over the file. The command text contains no
backslashes, because the legacy templates substitute it with ``re.sub``.
"""

import os
import shlex
import sys
from pathlib import Path
from typing import Dict, Optional

from oth.config import ENV_PREFIX, OthctlRuntimeConfig, get_config


def _absolute(path: Optional[str]) -> Optional[str]:
    return None if path is None else str(Path(path).absolute())


def command_prefix(config_file: Path, cfg: Optional[OthctlRuntimeConfig] = None) -> str:
    """Environment assignments and the interpreter, ready for ``-m module``.

    The job loads the settings that ``write_config_file`` saved. Only the machine
    name cannot come from that file, because the config reads it first.
    """
    cfg = cfg or get_config()
    return " ".join(
        [
            # The harness directory holds the oth package; keep any existing path
            f"PYTHONPATH={shlex.quote(str(cfg.harness_dir))}${{PYTHONPATH:+:$PYTHONPATH}}",
            f"OTHCTL_MACHINE={shlex.quote(cfg.machine_name)}",
            "OTHCTL_USE_CONFIG_FILE=1",
            f"OTHCTL_CONFIG_FILE={shlex.quote(str(config_file))}",
            shlex.quote(sys.executable),
        ]
    )


# Settings that locate the config file, are the job's own or are given to it separately
_NOT_IN_FILE = (
    "OTHCTL_CONFIG_FILE",
    "OTHCTL_USE_CONFIG_FILE",
    "OTHCTL_MACHINE",
    "OTHCTL_LOG_FILE",  # the log file of a job is the run's own
)
_PATH_SETTINGS = (
    "OTHCTL_DB_SQLITE_PATH",
    "OTHCTL_DB_TF_PATH",
    "OTHCTL_PATH_TO_TESTS",
    "OTHCTL_PATH_TO_RUN_ARCHIVE",
    "OTHCTL_PATH_TO_SSPACE",
)
CONFIG_FILENAME = ".oth.ini"


def write_config_file(path_to_run: str, cfg: Optional[OthctlRuntimeConfig] = None) -> Path:
    """Write every ``OTHCTL_`` setting of the harness to the run archive, as a
    config file that a job can load with ``OTHCTL_CONFIG_FILE``.

    The settings are the ones in effect, whether they came from the environment,
    a config file or an override, passwords and tokens included. Paths are made
    absolute. The file is created readable by its owner only and never by anyone
    else, not even briefly, because it holds secrets.
    """
    cfg = cfg or get_config()
    settings = {
        name: value
        for name, value in cfg.settings.items()
        if name.startswith("OTHCTL_")
        and name not in _NOT_IN_FILE
    }
    for name in _PATH_SETTINGS:
        if name in settings:
            settings[name] = _absolute(settings[name])

    lines = ["[oth]"]
    lines += [
        f"{name[len(ENV_PREFIX):].lower()} = {value}"
        for name, value in sorted(settings.items())
    ]
    Path(path_to_run).mkdir(parents=True, exist_ok=True)
    path = Path(path_to_run, CONFIG_FILENAME)
    # A file left by an earlier call is read-only, so replace it. The mode is
    # given at creation so that the secrets are never readable by others.
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    with os.fdopen(descriptor, "w") as config_file:
        config_file.write("\n".join(lines) + "\n")
    return path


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


def resubmit_run_command(
    prefix: str,
    application: str,
    test: str,
    max_resubmit: int,
    path_to_build: Optional[str] = None,
) -> str:
    """The command that resubmits the test. With ``path_to_build`` the new run
    reuses that build, otherwise it makes its own."""
    command = (
        f"{prefix} -m oth.job.resubmit"
        f" --application {shlex.quote(application)} --test {shlex.quote(test)}"
        f" --max-resubmit {max_resubmit}"
    )
    if path_to_build is not None:
        command += f" --path-to-build {shlex.quote(path_to_build)}"
    return command
