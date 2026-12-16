"""Check the results of a run, from inside a batch job.

python -m oth.job.check --run-id ID --path-to-test DIR --path-to-run DIR
"""

import argparse as ap
import sys
from pathlib import Path
from typing import List, Optional

from oth.config import init_config
from oth.job import run_id
from oth.libraries.check_run import check_run
from oth.libraries.output_hub import oh


def main(argv: Optional[List[str]] = None) -> int:
    parser = ap.ArgumentParser(description="Check the results of a run.")
    parser.add_argument(
        "--run-id", type=run_id, required=True, help="the id of the run (a UUID)"
    )
    parser.add_argument(
        "--path-to-test",
        type=Path,
        required=True,
        help="the test directory: <tests root>/<application>/<test>",
    )
    parser.add_argument(
        "--path-to-run",
        type=Path,
        required=True,
        help="the run archive of the run",
    )
    args = parser.parse_args(argv)

    oh.configure_from_config(init_config())
    return check_run(args.run_id, args.path_to_test, args.path_to_run)


if __name__ == "__main__":
    sys.exit(main())
