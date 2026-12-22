import argparse as ap
import sys

from oth.libraries.input_files import OthInputFile
from oth.libraries.output_hub import oh
from oth.libraries.regression_test import Harness


def run(args: ap.Namespace) -> None:

    if args.application:
        input_file = OthInputFile(tests=[[args.application, args.test]])
    else:
        oh.log_info("reading the harness input file")
        input_file = OthInputFile(
            inputfilename=getattr(args, "input_file", "oth.input"),
            app_filter=args.app_filter,
            test_filter=args.test_filter,
        )
        oh.log_info("completed reading the harness input file")

    if len(input_file.get_tests()) == 0:
        oh.print("No tests were found in the input file. Aborting!")
        sys.exit(0)

    oth = Harness(
        input_file,
        args.output,
        args.separate_build_stdio,
        args.reuse_first_build,
        args.reuse_build_from_id,
        max_resubmit=args.max_resubmit,
        shuffle=args.shuffle,
    )
    oh.log_info(f"created an instance of the harness: {oth}")

    oh.log_info("running the harness tasks")
    oth.run_me()
    oh.log_info("completed running the harness tasks")
