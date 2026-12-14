#!/usr/bin/env python3

# %Authors%

# Python imports.
import sys
import os
import shlex
import subprocess
import time
import re
from pathlib import Path

# Local imports.
from oth.config import get_config
from oth.libraries.job_commands import (
    check_run_command,
    command_prefix,
    log_execute_end,
    log_execute_start,
    resubmit_run_command,
    write_config_file,
)
from oth.libraries.output_hub import oh
from oth.machine_types.base_machine import BaseMachine
from oth.libraries.rgt_test import RgtTest

class Linux_x86_64(BaseMachine):

    def __init__(self,
                 name='Linux x86_64',
                 scheduler=None,
                 apptest=None,
                 separate_build_stdio=False):

        # process test input file. The subtest knows the path to the
        # the test input file.
        path_to_test_input_file = apptest.path_of_test_input_file_ini
        using_yaml = False
        # if ini does not exist, try yaml
        if not Path(path_to_test_input_file).is_file():
            path_to_test_input_file = apptest.path_of_test_input_file_yaml
            using_yaml = True

        # Now tell the base machine if it needs a jinja template or not
        BaseMachine.__init__(self,
                             name=name,
                             scheduler_type=scheduler,
                             apptest=apptest,
                             separate_build_stdio=separate_build_stdio,
                             use_jinja2=using_yaml)

        self._rgt_test = RgtTest(path_to_test_input_file)
        self._rgt_test.read_input_file()

        # Add test parameters needed by the harness
        harness_parameters = {}
        harness_parameters['results_dir'] = self.apptest.get_path_to_runarchive()
        harness_parameters['working_dir'] = self.apptest.get_path_to_workspace_run()
        harness_parameters['build_dir'] = self.apptest.get_path_to_workspace_build()
        harness_parameters['scripts_dir'] = self.apptest.get_path_to_scripts()
        harness_parameters['harness_id'] = self.apptest.get_harness_id()
        run_id = self.apptest.get_harness_id()
        run_archive = self.apptest.get_path_to_runarchive()
        # The commands that run in the job load the settings saved here
        self._job_prefix = command_prefix(write_config_file(run_archive))
        prefix = self._job_prefix
        harness_parameters['log_execute_start'] = log_execute_start(run_id, prefix, run_archive)
        harness_parameters['log_execute_end'] = log_execute_end(run_id, prefix, run_archive)
        harness_parameters['check_run'] = check_run_command(
            run_id, prefix, self.apptest.get_path_to_test(), run_archive
        )
        self._rgt_test.harness_parameters.update(harness_parameters)
        self._rgt_test.print_test_parameters()

    def set_max_submissions(self, max_submissions):
        """Gives the batch script {{max_submissions}} and {{resubmit_run}}.

        The second is the command that resubmits the test with the settings of
        this harness, and with one less submission allowed. -1 means no limit.
        """
        self._rgt_test.harness_parameters = {"max_submissions": str(max_submissions)}
        self._rgt_test.harness_parameters.update({
            "resubmit_run": resubmit_run_command(
                self._job_prefix,
                self.apptest.getNameOfApplication(),
                self.apptest.getNameOfSubtest(),
                max_submissions,
                # Only a run that reuses a build, by --reuse-first-build or
                # --reuse-build-from-id, passes it on. Others build again.
                self.apptest.get_path_to_workspace_build() if get_config().reuse_build_from else None,
            )
        })

    @property
    def test_config(self):
        return self._rgt_test
