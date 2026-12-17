#! /usr/bin/env python3

import collections
import concurrent.futures
import random  # for shuffle
import time

# Harness package imports.
from oth.config import get_config
from oth.libraries import apptest
from oth.libraries.output_hub import oh
from oth.libraries.rgt_state import RgtState
from oth.libraries.subtest_factory import SubtestFactory


class Harness:
    # Defines the harness log file name.
    LOGGER_NAME = __name__

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # Special methods                                                 @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@

    def __init__(
        self,
        oth_input_file,
        stdout_stderr,
        separate_build_stdio,
        reuse_first_build,
        reuse_build_from_id,
        max_resubmit=0,
        shuffle=False,
    ):
        self.__tests = oth_input_file.get_tests()
        self.__apptests_dict = collections.OrderedDict()
        self.__app_subtests = []
        self.__stdout_stderr = stdout_stderr
        self.__num_workers = 1
        self.__separate_build_stdio = separate_build_stdio
        self.__reuse_first_build = reuse_first_build
        self.__reuse_build_from_id = reuse_build_from_id
        self.__max_resubmit = max_resubmit
        self.__shuffle = shuffle
        self._form_app_tests()

        currenttime = time.localtime()
        time_stamp = time.strftime("%Y%m%d_%H%M%S", currenttime)
        self.__timestamp = time_stamp

        self.__launched_tests = 0
        self.__failed_tests = 0
        self.__failed_test_list = []

    def __str__(self):
        message = (
            "\nPath to tests: " + get_config().path_to_tests + "\n"
            "Tests: " + str(self.__tests) + "\n"
        )
        return message

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # End of special methods                                          @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # Public methods.                                                 @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    def run_me(self, my_warning_messages=None):

        self.__run_me(my_warning_messages)

    def __run_me(self, my_warning_messages):
        # Log the start of the harness.
        message = "Start of harness."
        oh.log_info(message)

        # Log the command line warning messages
        if my_warning_messages:
            oh.log_info(my_warning_messages)

        # Mark status as tasks not completed.
        self.__returnState = RgtState.ALL_TASKS_NOT_COMPLETED

        # Form a collection of applications with their subtests.
        self.__app_subtests = self._form_collection_of_tests()

        # Run subtests
        self.__run_subtests_asynchronously()

        # If we get to this point mark all task as completed.
        self.__returnState = RgtState.ALL_TASKS_COMPLETED

        message = "End of harness."
        oh.log_info(message)
        return

    def _form_app_tests(self):
        """Sets up __apptests_dict. Keys are application name, values are list of test names."""
        application_names = set()
        for test in self.__tests:
            appname = test[0]
            testname = test[1]
            if appname not in application_names:
                application_names.add(appname)
                self.__apptests_dict[appname] = []
            self.__apptests_dict[appname].append(testname)

    def _form_collection_of_tests(self):
        app_subtests = []
        for appname, tests in self.__apptests_dict.items():
            for testname in tests:
                subtest = SubtestFactory.make_subtest(
                    name_of_application=appname,
                    name_of_subtest=testname,
                    tag=self.__timestamp,
                )

                app_subtests.append(subtest)
        if self.__shuffle:
            random.shuffle(app_subtests)
        return app_subtests

    def __do_subtest_tasks(self, subtest):
        """Builds and submits one subtest."""
        return apptest.start_application_test(
            subtest,
            self.__stdout_stderr,
            self.__separate_build_stdio,
            self.__reuse_first_build,
            self.__reuse_build_from_id,
            self.__max_resubmit,
        )

    def __run_subtests_asynchronously(self):
        future_to_appname = {}

        # Submit futures by means of thread pool.
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=self.__num_workers
        ) as executor:
            for subtest in self.__app_subtests:
                # gracefully handle keyboard interrupts in main thread
                try:
                    future = executor.submit(self.__do_subtest_tasks, subtest)
                    future_to_appname[future] = (
                        f"{subtest.get_name_of_application()}.{subtest.get_name_of_subtest()}"
                    )
                except KeyboardInterrupt:
                    pass

            # Log when all job tasks are initiated.
            all_finished = False
            while not all_finished:
                # gracefully handle keyboard interrupts in main thread
                try:
                    for my_future in concurrent.futures.as_completed(future_to_appname):
                        # appname is appname.testname, as set above
                        appname = future_to_appname[my_future]

                        # Check if an exception has been raised
                        my_future_exception = my_future.exception()
                        if my_future_exception:
                            message = f"Test {appname} exception encountered:\n{my_future_exception}"
                            oh.log_critical(message)

                        subtest_result = my_future.result()
                        if subtest_result:
                            self.__launched_tests += 1
                            oh.print(f"Test {appname} is launched.")

                        else:
                            self.__failed_tests += 1
                            self.__failed_test_list.append(appname)
                            message = f"Test {appname} failed to launch."
                            oh.log_error(message)
                    all_finished = True
                except KeyboardInterrupt:
                    pass

            oh.print(
                f"Launched {self.__launched_tests} tests, failed to launch {self.__failed_tests} tests."
            )
            if self.__failed_tests:
                oh.log_error("Failed tests:")
                for t in self.__failed_test_list:
                    oh.log_error(f"\t{t}")

        return

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # End of private methods.                                         @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
