#!/usr/bin/env python3
#
# Author: Veronica G. Vergara L.
#
"""The base class for all machine classes"""

# Python imports
import os
import shutil
import subprocess
import sys
from abc import ABCMeta, abstractmethod
from pathlib import Path
from typing import Optional

# Harness imports
from oth.config import get_config
from oth.libraries.output_hub import oh
from oth.machine_types import linux_utilities
from oth.schedulers import SchedulerJob, create_scheduler


class BaseMachine(metaclass=ABCMeta):
    """BaseMachine represents a compute resource and has the following
        properties:

    Attributes:
        name: string representing the system's name
        scheduler: an object of the BaseScheduler class

    Methods:
        get_machine_name:
        print_machine_info:
        print_scheduler_info:
        set_numNodes:
    """

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # Special methods                                                 @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@

    # The constructor of class base_machine.
    def __init__(
        self,
        name,
        scheduler_type,
        apptest,
        separate_build_stdio=False,
        use_jinja2=False,
    ):

        self.__name = name

        self.__scheduler = create_scheduler(scheduler_type, use_jinja2=use_jinja2)
        """An object of type BaseScheduler : This object is the job resource scheduler. See the
           classs SchedulerFactory for more details."""

        self.job_id: Optional[str] = None
        """The id the scheduler gave to the last submitted job."""

        self.__apptest = apptest
        self.__separate_build_stdio = separate_build_stdio

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # Public methods.                                                 @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    @property
    def scheduler(self):
        """Returns the scheduler."""
        return self.__scheduler

    @property
    def apptest(self):
        """Object of type subtest : The object subtest for the application-test."""
        return self.__apptest

    @property
    def machine_name(self):
        """str: The name of the machine."""
        return self.__name

    @property
    def separate_build_stdio(self):
        """bool: If true, separate build into stdout and stderr"""
        return self.__separate_build_stdio

    @property
    def check_command(self):
        """Returns the check command string. If no check command string then returns None."""
        return self.test_config.get_check_command()

    @property
    @abstractmethod
    def test_config(self):
        return

    def get_machine_name(self):
        """Return a string with the system's name."""
        return self.__name

    def get_scheduler_type(self):
        """Return a string with the schedulers's name."""
        return self.scheduler.name

    def get_scheduler_template_file_name(self):
        """Return a string with the name of the scheduler's template file."""
        return self.scheduler.batch_script_template_file

    def submit_batch_script(self):
        """Submits the batch script to the job resource manager of scheduler.

        Returns
        -------
        int
            The exit status of submitting the batch script to the scheduler. An
            exit_status of 0 indicates success, other wise failure.
        """
        message = "Submitting a batch script."
        oh.log_info(message)

        currentdir = os.getcwd()
        message = f"The initial directory is {currentdir}"
        oh.log_info(message)

        new_env = None
        exit_status = linux_utilities.submit_batch_script(self, new_env)

        if exit_status != 0:
            message = f"Unsuccessful batch script submission with exit status of {exit_status}."
            oh.log_critical(message)
        else:
            message = (
                f"Successful batch script submission with exit status of {exit_status}."
            )
            oh.log_info(message)

        return exit_status

    def submit_to_scheduler(self, batchfilename):
        """Return the jobID for the submission."""

        # If not already in run archive dir, change working directory
        cwd = os.getcwd()
        ra_dir = self.apptest.get_path_to_runarchive()
        if cwd != ra_dir:
            os.chdir(ra_dir)

        scheduler_job = SchedulerJob(batchfilename)

        submit_exit_value = self.scheduler.submit_job(scheduler_job)

        if cwd != ra_dir:
            os.chdir(cwd)

        self.job_id = scheduler_job.id

        return submit_exit_value

    def make_batch_script(self):
        """Creates the batch script for running the test.

        We use the template strategy pattern for creating the batch script.
        This method serves as the interface and each machine will implement its
        private method to make the batch script - i.e., every subclass of
        BaseMachine must implement the method _make_batch_script.

        Returns
        -------
        bool
            True if successful creation of batch file.
        """
        oh.log_info("Start of making a batch script.")

        currentdir = os.getcwd()
        message = f"The initial directory is {currentdir}"
        oh.log_info(message)

        bstatus = self._make_batch_script()

        oh.log_info("End of making a batch script.")
        return bstatus

    def build_executable(self):
        """Executes the build command and returns the exit status of the build command.

        Returns
        -------
        int
            The exit status of the build command.

        """
        oh.log_info("Start of buiding executable.")

        currentdir = os.getcwd()
        oh.log_info(f"The initial directory is {currentdir}")

        path_to_source = self.apptest.get_path_to_source()
        path_to_build_directory = self.apptest.get_path_to_workspace_build()
        path_to_runarchive_directory = self.apptest.get_path_to_runarchive()

        message = (
            f"Path to Source: {path_to_source}\n"
            f"Path to Build: {path_to_build_directory}\n"
            f"Path to run archive: {path_to_runarchive_directory}"
        )
        oh.print(message)

        if (
            get_config().reuse_build_from
            and Path(get_config().reuse_build_from).exists()
        ):
            oh.log_info(
                f"Skipping build, re-using the build from {get_config().reuse_build_from}"
            )
            return 0

        # Copy the source to the build directory.
        copy_rc = self._copy_source_to_build_directory()
        # short-circuit if the copy failed
        if copy_rc != 0:
            return copy_rc

        oh.log_info("Copied source to build directory.")

        # We now change directories to the build directory.
        os.chdir(path_to_build_directory)

        message = f"Changed to  build directory {path_to_build_directory}. Commencing build ..."
        oh.log_info(message)

        # We run the build command.
        new_env = None
        exit_status = self._build_executable(new_env)

        message = f"The build exit status is {exit_status}."
        if exit_status == 0:
            oh.log_info(message)
        else:
            oh.log_critical(message)

        # We now change back to starting directory.
        os.chdir(currentdir)

        message = f"Changed back to Scripts directory {currentdir}."
        oh.log_info(message)

        message = "End of buiding executable."
        oh.log_info(message)

        return exit_status

    def run_local_script(self):
        """Executes the batch script interactively and returns the exit status

        Returns
        -------
        int
            The exit status of the script.

        """
        exit_status = linux_utilities.run_local_script(self)
        return exit_status

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # End of public methods.                                          @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # Private methods.                                                @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@

    def _build_executable(self, new_env):
        exit_status = linux_utilities.build_executable(self, new_env)
        return exit_status

    def _make_batch_script(self):
        bstatus = linux_utilities.make_batch_script_for_linux(self)
        return bstatus

    def _copy_source_to_build_directory(self):
        path_to_source = self.apptest.get_path_to_source()
        path_to_test_source = self.apptest.get_path_to_test_source()
        path_to_build_directory = self.apptest.get_path_to_workspace_build()

        if (
            get_config().reuse_build_from
            and Path(get_config().reuse_build_from).exists()
        ):
            oh.log_info("OTHCTL_REUSE_BUILD_FROM set, skipping copying Source.")
            return 0

        shutil.copytree(src=path_to_source, dst=path_to_build_directory, symlinks=True)
        # If a Source directory exists inside test, overlay that over source directory
        if Path(path_to_test_source).exists():
            # Python 3.8 adds the dirs_exist_ok keyword to allow overwriting a destination
            # Prior to that, it's easier to use shell commands to do what we want
            if sys.version_info[0] == 3 and sys.version_info[1] >= 8:
                shutil.copytree(
                    src=path_to_test_source,
                    dst=path_to_build_directory,
                    symlinks=False,
                    dirs_exist_ok=True,
                )
            else:
                proc = subprocess.run(
                    [
                        "cp",
                        "-rTL",
                        os.path.realpath(path_to_test_source),
                        path_to_build_directory,
                    ]
                )
                if proc.returncode != 0:
                    oh.log_critical(
                        f"Encountered an error copying a test's Source directory from {path_to_test_source} to {path_to_build_directory}"
                    )
                    return proc.returncode
        return 0

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # End of private methods.                                         @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@


if __name__ == "__main__":
    oh.print("This is the BaseMachine class!")
