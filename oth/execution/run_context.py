"""The test config of a run and the commands that its batch script runs."""

from pathlib import Path
from typing import Optional

from oth.libraries.job_commands import (
    check_run_command,
    command_prefix,
    log_execute_end,
    log_execute_start,
    resubmit_run_command,
    write_config_file,
)
from oth.libraries.oth_test import TestDefinitionFile


class RunContext:
    """What every step of running one test shares.

    Attributes:
        apptest: the subtest, which knows the paths of the test and of its run.
        test_config: the TestDefinitionFile read from the test's input file.
        use_jinja2: whether the test uses the yaml input and so jinja2 templates.
    """

    def __init__(
        self,
        apptest,
        test_config: TestDefinitionFile,
        job_prefix: str,
        use_jinja2: bool,
        reuse_first_build: bool = False,
    ):
        self.apptest = apptest
        self.test_config = test_config
        self.use_jinja2 = use_jinja2
        self._job_prefix = job_prefix
        self.reuse_first_build = reuse_first_build

    @classmethod
    def create(cls, apptest, reuse_first_build: bool = False) -> "RunContext":
        """Read the test's input file and give its batch script the harness parameters.

        Saves the harness's settings to the run archive, for the job to load.
        """
        input_file = Path(apptest.path_of_test_input_file_ini)
        use_jinja2 = False
        # if ini does not exist, try yaml
        if not input_file.is_file():
            input_file = Path(apptest.path_of_test_input_file_yaml)
            use_jinja2 = True

        test_config = TestDefinitionFile(input_file)
        test_config.read_input_file()

        run_id = apptest.get_harness_id()
        run_archive = apptest.get_path_to_runarchive()
        # The commands that run in the job load the settings saved here
        prefix = command_prefix(write_config_file(run_archive))
        test_config.harness_params = {
            "results_dir": run_archive,
            "working_dir": apptest.get_path_to_workspace_run(),
            "build_dir": apptest.get_path_to_workspace_build(),
            "scripts_dir": apptest.get_path_to_scripts(),
            "harness_id": run_id,
            "log_execute_start": log_execute_start(run_id, prefix, run_archive),
            "log_execute_end": log_execute_end(run_id, prefix, run_archive),
            "check_run": check_run_command(
                run_id, prefix, apptest.get_path_to_test(), run_archive
            ),
        }
        test_config.log_parameters()
        return cls(apptest, test_config, prefix, use_jinja2, reuse_first_build)

    @property
    def run_local(self) -> bool:
        """True when the test runs in serial outside of a scheduler."""
        return bool(self.test_config.run_local)

    def set_max_submissions(self, max_submissions: int) -> None:
        """Gives the batch script {{max_submissions}} and {{resubmit_run}}.

        The second is the command that resubmits the test with the settings of
        this harness, and with one less submission allowed. -1 means no limit.
        """
        reuse_build: Optional[str] = (
            # Only a run that reuses a build, by --reuse-first-build or
            # --reuse-build-from-id, passes it on. Others build again.
            self.apptest.get_path_to_workspace_build()
            if self.reuse_first_build or self.apptest.reuse_build_from
            else None
        )
        # Not through the setter: resubmit_run is not a key of the input file
        self.test_config.harness_params.update(
            {
                "max_submissions": str(max_submissions),
                "resubmit_run": resubmit_run_command(
                    self._job_prefix,
                    self.apptest.get_name_of_application(),
                    self.apptest.get_name_of_subtest(),
                    max_submissions,
                    reuse_build,
                ),
            }
        )
