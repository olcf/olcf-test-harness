import argparse as ap
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

from oth.config import get_config
from oth.libraries.output_hub import oh
from oth.libraries.output_hub.terminal import is_terminal


def avail(args: ap.Namespace) -> None:
    path_to_tests = Path(str(get_config().path_to_tests)).absolute()
    tests: Dict[str, List[str]] = defaultdict(list)
    for input_file in path_to_tests.glob("*/*/Scripts/rgt_test_input.ini"):
        tests[input_file.parents[2].name].append(input_file.parents[1].name)
    for input_file in path_to_tests.glob("*/*/Scripts/rgt_test_input.yaml"):
        tests[input_file.parents[2].name].append(input_file.parents[1].name)

    if not tests:
        oh.print(f"No tests found in {path_to_tests}")
        return

    oh.print(f"Available tests in {path_to_tests}:\n")
    color = is_terminal(sys.stdout)
    for application in sorted(tests):
        heading = f"{application}:"
        oh.print(f"\033[1;36m{heading}\033[0m" if color else heading)
        for test in sorted(tests[application]):
            oh.print(f"    {test}")
