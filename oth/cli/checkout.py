import argparse as ap
import sys
from pathlib import Path
from typing import List

from oth.config import get_config
from oth.libraries.repositories import create_repository, get_type_of_repository
from oth.output_hub import oh
from oth.test_input_file import TestInputFile


def checkout(args: ap.Namespace) -> None:
    """Clone the application repositories of the tests in the input file."""
    input_file = TestInputFile(
        path=args.input_file,
        application_filter=args.application_filter,
    )
    applications: List[str] = []
    for application, _test in input_file.tests:
        if application not in applications:
            applications.append(application)

    if not applications:
        oh.print("No tests were found in the input file. Aborting!")
        sys.exit(0)

    destination = Path(str(get_config().path_to_tests))
    repository_type = str(get_type_of_repository())
    failed: List[str] = []
    for application in applications:
        oh.log_info(f"Start of cloning the repository of {application}")
        repository = create_repository(repository_type, application)
        if repository.clone(destination):
            oh.log_error(f"Cloning the repository of {application} failed.")
            failed.append(application)
        else:
            oh.print(f"Checked out {application}.")
        oh.log_info(f"End of cloning the repository of {application}")

    if failed:
        oh.print(f"Failed to check out: {', '.join(failed)}")
        sys.exit(1)
