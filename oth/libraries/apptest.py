#! /usr/bin/env python3

""" The apptest module encapsulates the application-test directory structure layout.

"""

# Python package imports
import shlex
import time
from datetime import datetime
import os
import sys
import copy
from types import *
from pathlib import Path

# NCCS Test Harness Package Imports
from oth.config import get_config
from oth.libraries.output_hub import oh
from oth.libraries.base_apptest import base_apptest
from oth.libraries.base_apptest import BaseApptestError
from oth.libraries.layout_of_apps_directory import AppTestLayout

#
# Inherits "AppTestLayout".
#
class subtest(base_apptest, AppTestLayout):
    """
    An instantiation of a single app+test to run.
    The class is derived from classes base_apptest and AppTestLayout.
    """

    def __init__(self,
                 name_of_application=None,
                 name_of_subtest=None,
                 number_of_iterations=-1,
                 tag=None):

        # Ensure that tag is not None.
        if (tag == None):
            keywords = {"timestamp" : tag}
            message = "The argument tag must not be None."
            raise ApptestImproperInstantiationError(message,keywords)

        base_apptest.__init__(self,
                              name_of_application,
                              name_of_subtest,
                              get_config().path_to_tests,
                              tag)

        AppTestLayout.__init__(self,
                                name_of_application,
                                name_of_subtest,
                                harness_id=tag)

        self.__number_of_iterations = -1

    #@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # Public methods.                                                 @
    #                                                                 @
    #@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@

    def start(self,
              stdout_stderr=None,
              separate_build_stdio=False,
              reuse_first_build=False,
              reuse_build_from_id=None,
              max_resubmit=0):
        """Builds and submits this test. Returns 1 when that fails."""
        oh.log_info(f"In {self.getNameOfApplication()} {self.getNameOfSubtest()} starting the test")

        if not self.check_paths():
            oh.log_error("Could not find all required paths.")
            message = "Could not find all required paths on the file system for application {app1}, test {test1}.".format(app1=self.getNameOfApplication(),
                                                                                                                        test1=self.getNameOfSubtest())
            oh.log_error(message)
            return 1

        oh.log_info("Start of starting test.")
        exit_code = self._start_test(stdout_stderr,
                                     separate_build_stdio=separate_build_stdio,
                                     reuse_first_build=reuse_first_build,
                                     reuse_build_from_id=reuse_build_from_id,
                                     max_resubmit=max_resubmit)
        oh.log_info("End of starting test")
        return 1 if exit_code else 0

    #@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # End of public methods.                                          @
    #                                                                 @
    #@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@


    #@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # Private methods.                                                @
    #                                                                 @
    #@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    def _start_test(self,
                    stdout_stderr,
                    separate_build_stdio=False,
                    reuse_first_build=False,
                    reuse_build_from_id=None,
                    max_resubmit=0):

        # If the file kill file exits then remove it.
        pathtokillfile = self.get_path_to_kill_file()
        if os.path.lexists(pathtokillfile):
            os.remove(pathtokillfile)

        # if reusing first build & OTHCTL_REUSE_BUILD_FROM not already set, set it
        if reuse_first_build:
            if not get_config().reuse_build_from:
                # Set a dummy value so that the test driver knows to update the value
                get_config().set_config_override("reuse_build_from", "SETME")

        # if reusing first build & OTHCTL_REUSE_BUILD_FROM not already set, set it
        if reuse_build_from_id:
            # Check if test_id exists in the run archive
            target_build_runarchive_path = os.path.join(os.path.dirname(self.get_path_to_runarchive()), reuse_build_from_id)
            if not Path(target_build_runarchive_path).exists():
                oh.log_critical(f"Could not find test_id {reuse_build_from_id} in {target_build_runarchive_path}.")
                return 1
            # Check if build_directory from test_id still exists
            target_builddir_path = os.path.realpath(os.path.join(target_build_runarchive_path, self.test_build_dirname))
            if not Path(target_builddir_path).exists():
                oh.log_critical(f"Could not find build_directory from test_id {reuse_build_from_id} in {target_builddir_path}.")
                return 1
            # if all checks pass, we're good to set it
            get_config().set_config_override("reuse_build_from", target_builddir_path)
            oh.log_info(f"Re-using build from test_id {reuse_build_from_id}, found in {target_builddir_path}.")

        # Imported here because the test driver itself creates subtests
        from oth.libraries.test_driver import run_test

        # This will automatically build & submit
        exit_status = run_test(self.getNameOfApplication(),
                               self.getNameOfSubtest(),
                               separate_build_stdio=separate_build_stdio,
                               max_resubmit=max_resubmit)
        if exit_status > 0:
            oh.log_critical(f"Starting the test has failed with exit value {exit_status}.")
            return 1
        oh.log_info("The test has been started sucessfully.")

    #@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # End of private methods.                                         @
    #                                                                 @
    #@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@

class ApptestImproperInstantiationError(BaseApptestError):
    """Raised when the class subtest is instantiated with improper parameters."""
    def __init__(self,
                 message,
                 args):
        self.__message = message
        self.__args = args
        return

    @property
    def message(self):
        return self.__message

def start_application_test(app_test,
                           stdout_stderr,
                           separate_build_stdio=False,
                           reuse_first_build=False,
                           reuse_build_from_id=None,
                           max_resubmit=0):
    oh.print(f"Starting {app_test.getNameOfApplication()}.{app_test.getNameOfSubtest()}.")

    # Non-zero exit status is failure
    if app_test.start(stdout_stderr=stdout_stderr,
                      separate_build_stdio=separate_build_stdio,
                      reuse_first_build=reuse_first_build,
                      reuse_build_from_id=reuse_build_from_id,
                      max_resubmit=max_resubmit):
        return False
    return True
