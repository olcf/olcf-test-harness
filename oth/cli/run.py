import argparse as ap
import sys

from oth.libraries.output_hub import oh
from oth.libraries.regression_test import Harness
from oth.test_input_file import TestInputFile


def run(args: ap.Namespace) -> None:

    if args.application:
        input_file = TestInputFile(tests=[(args.application, args.test)])
    else:
        oh.log_info("reading the harness input file")
        input_file = TestInputFile(
            path=getattr(args, "input_file", "oth.input"),
            application_filter=args.application_filter,
            test_filter=args.test_filter,
        )
        oh.log_info("completed reading the harness input file")

    if len(input_file.tests) == 0:
        oh.print("No tests were found in the input file. Aborting!")
        sys.exit(0)

    harness = Harness(
        input_file,
        args.separate_build_stdio,
        args.reuse_first_build,
        args.reuse_build_from_id,
        max_resubmit=args.max_resubmit,
        shuffle=args.shuffle,
    )

    oh.log_info("running the harness tasks")
    harness.run()
    oh.log_info("completed running the harness tasks")
