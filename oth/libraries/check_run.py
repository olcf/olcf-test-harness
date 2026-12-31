"""Checks the results of a run: the check and report commands, and the metrics.

This needs no scheduler. The run is found from the paths of its test and
its run archive, which the job is given. It reads nothing from the database.
"""

import os
import shlex
import subprocess
from pathlib import Path
from typing import Callable, Dict, TypeVar, Union
from uuid import UUID

from oth.config import get_config
from oth.db import Event, EventName, EventState, Metrics, get_db_hub
from oth.libraries import event_files
from oth.libraries.apptest import AppTest
from oth.libraries.oth_test import TestDefinitionFile
from oth.output_hub import oh


def form_proper_command_line(path_to_scripts: str, command_line: str) -> str:
    """The command line with its program given as a path in the Scripts directory."""
    program, *args = shlex.split(command_line)
    return " ".join([f"{path_to_scripts}/{program}"] + args)


METRICS_FILENAME = "metrics.txt"

T = TypeVar("T")


def parse_metrics(path: Union[Path, str]) -> Dict[str, Union[int, float, str]]:
    """Read ``metric = value`` lines. Numbers are stored as numbers.

    Lines starting with # are comments. Spaces in a name become underscores.
    Returns an empty dict when the file does not exist.
    """
    metrics: Dict[str, Union[int, float, str]] = {}
    if not Path(path).is_file():
        oh.log_info(f"File {METRICS_FILENAME} not found")
        return metrics

    with open(path) as metrics_file:
        for line in metrics_file:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.split("=")
            if len(parts) != 2:
                oh.log_error(
                    f"Found a line in {METRICS_FILENAME} with 0 or >1 equals "
                    f"signs:\n{line.strip()}"
                )
                continue
            name = parts[0].strip().replace(" ", "_")
            value = parts[1].strip()
            if not name:
                oh.log_warning(f"Skipping line with no metric name: {line.strip()}")
                continue
            if not value:
                oh.log_warning(f"Skipping metric with no value: {name}")
                continue
            metrics[name] = _to_number(value)
    return metrics


def _to_number(value: str) -> Union[int, float, str]:
    for convert in (int, float):
        try:
            return convert(value)
        except ValueError:
            pass
    return value


def read_test_config(apptest) -> TestDefinitionFile:
    """The parsed test input file (ini, or yaml when there is no ini)."""
    path = apptest.path_of_test_input_file_ini
    if not Path(path).is_file():
        path = apptest.path_of_test_input_file_yaml
    test_config = TestDefinitionFile(path)
    test_config.read_input_file()
    return test_config


def _run_in(directory: str, run: Callable[[], T]) -> T:
    """Call ``run()`` from ``directory``, then return to where we were."""
    starting_dir = os.getcwd()
    os.chdir(directory)
    try:
        return run()
    finally:
        os.chdir(starting_dir)


def _run_check_command(apptest, check_command: str) -> int:
    command_line = form_proper_command_line(
        apptest.get_path_to_scripts(), check_command
    )
    oh.log_info(f"The check command line is {command_line}.")

    def run() -> int:
        with open("output_check.txt", "w") as output:
            process = subprocess.Popen(
                command_line, shell=True, stdout=output, stderr=subprocess.STDOUT
            )
            return process.wait()

    exit_status = _run_in(apptest.get_path_to_runarchive(), run)
    oh.log_info(f"The check command return code {exit_status}.")
    return exit_status


def _run_report_command(apptest, report_command: str) -> int:
    path_to_script = os.path.join(apptest.get_path_to_scripts(), report_command)
    oh.log_info(f"Running the report script {path_to_script}.")

    def run() -> int:
        with open("output_report.txt", "w") as output:
            process = subprocess.Popen(
                shlex.split(path_to_script), stdout=output, stderr=subprocess.STDOUT
            )
            return process.wait()

    return _run_in(apptest.get_path_to_runarchive(), run)


def _log_metrics(apptest) -> None:
    """Write the metrics of the run, if it produced any, to the database."""
    run_id = apptest.get_harness_id()
    metrics = _run_in(
        apptest.get_path_to_runarchive(), lambda: parse_metrics(METRICS_FILENAME)
    )
    if not metrics:
        oh.log_info("No metrics found to log to the database")
        return
    try:
        get_db_hub().log_metrics(
            Metrics(run_id, metrics),
            application=apptest.get_name_of_application(),
            test=apptest.get_name_of_subtest(),
        )
    except (TypeError, ValueError) as e:
        oh.log_error(f"The metrics are not logged to the database: {e}")


def check_apptest(apptest) -> int:
    """Run the check and report commands of a run, log the metrics and the
    CHECK events, and return the exit value of the check command."""
    run_id = apptest.get_harness_id()
    run_archive = apptest.get_path_to_runarchive()
    db = get_db_hub()

    def log_event(event: Event, application: str, test: str) -> None:
        db.log_event(event, application=application, test=test)
        event_files.write_event_file(event, run_archive)

    log_event(
        Event(run_id, EventName.CHECK, EventState.STARTED),
        apptest.get_name_of_application(),
        apptest.get_name_of_subtest(),
    )

    exit_value = 1
    try:
        test_config = read_test_config(apptest)
        exit_value = _run_check_command(apptest, test_config.check_command)
        oh.log_info(f"The check command return status is {exit_value}.")

        report_command = test_config.report_command
        if report_command:
            _run_report_command(apptest, report_command)
        else:
            oh.log_info("No report command provided, skipping report step.")

        _log_metrics(apptest)
    except Exception as e:
        oh.log_critical(f"The check failed: {e}", exc_info=True)
        exit_value = 1

    log_event(
        Event(
            run_id,
            EventName.CHECK,
            EventState.SUCCESSFUL if exit_value == 0 else EventState.FAILED,
            details={"exit_code": exit_value},
        ),
        apptest.get_name_of_application(),
        apptest.get_name_of_subtest(),
    )
    return exit_value


def check_run(
    run_id: Union[UUID, str],
    path_to_test: Union[Path, str],
    path_to_run: Union[Path, str],
) -> int:
    """Check the run with this id. Nothing is read from the database.

    The application and the test are the last two parts of `path_to_test`, the tests
    root is two levels above it, and the run archive root is found from `path_to_run`:
    <run_archive_root>/<app>/<test>/Run_Archive/<run id>."""
    path_to_test = Path(path_to_test).absolute()
    path_to_run = Path(path_to_run).absolute()

    get_config().set_config_override("path_to_tests", str(path_to_test.parent.parent))
    get_config().set_config_override("path_to_run_archive", str(path_to_run.parents[3]))
    apptest = AppTest(
        name_of_application=path_to_test.parent.name,
        name_of_subtest=path_to_test.name,
        tag=str(run_id),
    )
    with oh.log_to(apptest.path_to_logfile):
        return check_apptest(apptest)
