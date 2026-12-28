#! /usr/bin/env python3

import random
import time

from oth.libraries.output_hub import oh
from oth.libraries.subtest_factory import SubtestFactory


class Harness:
    """Creates, builds and submits every test listed in the input file."""

    def __init__(
        self,
        input_file,
        separate_build_stdio,
        reuse_first_build,
        reuse_build_from_id,
        max_resubmit=0,
        shuffle=False,
    ):
        self.tests = input_file.tests
        self.separate_build_stdio = separate_build_stdio
        self.reuse_first_build = reuse_first_build
        self.reuse_build_from_id = reuse_build_from_id
        self.max_resubmit = max_resubmit
        self.shuffle = shuffle
        self.timestamp = time.strftime("%Y%m%d_%H%M%S", time.localtime())

    def run(self):
        """Starts every test in sequence and reports how many launched."""
        subtests = self._make_subtests()
        launched = 0
        failed = []

        for subtest in subtests:
            name = (
                f"{subtest.get_name_of_application()}.{subtest.get_name_of_subtest()}"
            )
            oh.print(f"Starting {name}.")
            try:
                # start() returns 0 on success.
                success = not subtest.start(
                    separate_build_stdio=self.separate_build_stdio,
                    reuse_first_build=self.reuse_first_build,
                    reuse_build_from_id=self.reuse_build_from_id,
                    max_resubmit=self.max_resubmit,
                )
            except Exception as exc:
                oh.log_critical(f"Test {name} exception encountered:\n{exc}")
                success = False

            if success:
                launched += 1
                oh.print(f"Test {name} is launched.")
            else:
                failed.append(name)
                oh.log_error(f"Test {name} failed to launch.")

        oh.print(f"Launched {launched} tests, failed to launch {len(failed)} tests.")
        if failed:
            oh.log_error("Failed tests:")
            for name in failed:
                oh.log_error(f"\t{name}")

    def _make_subtests(self):
        """Returns one subtest object per (application, test) pair."""
        subtests = [
            SubtestFactory.make_subtest(
                name_of_application=app_name,
                name_of_subtest=test_name,
                tag=self.timestamp,
            )
            for app_name, test_name in self.tests
        ]
        if self.shuffle:
            random.shuffle(subtests)
        return subtests
