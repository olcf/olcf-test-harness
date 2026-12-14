"""Resubmit a test, from inside a batch job.

python -m oth.job.resubmit --application APP --test TEST --max-resubmit N \
    [--path-to-build DIR]

The new run is a new instance of the test with the settings of the run that
resubmits it. ``--max-resubmit`` is how many more times the test may resubmit
itself, as the batch script has it in {{max_submissions}}: 0 does nothing, -1 is
no limit, and the new run is given one less. With ``--path-to-build`` the new run
reuses that build instead of building again.
"""

import argparse as ap
import sys
from pathlib import Path
from typing import List, Optional

from oth.config import RUN, get_config, init_config
from oth.libraries.output_hub import oh
from oth.libraries.test_driver import run_test


def max_resubmit(value: str) -> int:
    """An argparse type for a count of resubmissions, where -1 means no limit."""
    try:
        count = int(value)
    except ValueError:
        count = -2
    if count < -1:
        raise ap.ArgumentTypeError(
            f"invalid count {value!r}, expected 0, a positive number, or -1"
        )
    return count


def main(argv: Optional[List[str]] = None) -> int:
    parser = ap.ArgumentParser(description="Resubmit a test.")
    parser.add_argument("--application", required=True, help="the application name")
    parser.add_argument("--test", required=True, help="the test name")
    parser.add_argument(
        "--max-resubmit",
        type=max_resubmit,
        required=True,
        help="how many more times the test may resubmit itself; 0 for none, -1 for no limit",
    )
    parser.add_argument(
        "--path-to-build",
        type=Path,
        help="reuse this build directory instead of building again",
    )
    args = parser.parse_args(argv)

    if args.max_resubmit == 0:
        print("No resubmit")
        return 0

    oh.configure_from_config(init_config(required=RUN))
    if args.path_to_build is not None:
        if not args.path_to_build.is_dir():
            oh.log_critical(f"The build directory {args.path_to_build} does not exist.")
            return 1
        build = str(args.path_to_build.absolute())
        get_config().set_config_override("reuse_build_from", build)

    remaining = args.max_resubmit if args.max_resubmit < 0 else args.max_resubmit - 1
    return run_test(
        args.application, args.test, max_resubmit=remaining
    )


if __name__ == "__main__":
    sys.exit(main())
