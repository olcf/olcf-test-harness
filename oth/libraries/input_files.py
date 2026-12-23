import re
from typing import List, Optional, Tuple

# My harness package imports
from oth.config import get_config
from oth.libraries.output_hub import oh


class OthInputFile:
    # These are the keywords in the input file.
    test_entry = "test"
    include_entry = "include"
    comment_line_entry = "#"

    def __init__(
        self,
        inputfilename="rgt.input",
        app_filter=None,
        test_filter=None,
        tests: Optional[List[Tuple[str, str]]] = None,
    ):

        self.__tests: List[Tuple[str, str]] = []
        self.__path_to_tests = get_config().path_to_tests
        self.__inputFileName = inputfilename

        if tests is not None:
            # Explicit [application, test] pairs replace the input file.
            self.__tests = tests
        else:
            self.__read_file(
                self.__inputFileName, app_filter=app_filter, test_filter=test_filter
            )

        if not self.__path_to_tests:
            raise ValueError(
                "Path_to_tests was not set by OTHCTL_PATH_TO_TESTS or Path_to_tests in the input file."
            )

    def __read_file(self, input_file, app_filter=None, test_filter=None):
        with open(input_file) as ifile_obj:
            lines = ifile_obj.readlines()

        for tmpline in lines:
            # If this is a comment line, then continue to next line.
            if self.__is_comment_line(tmpline):
                continue

            words = str.split(tmpline)

            # If there are no words, then continue to next line.
            if len(words) == 0:
                continue

            # Convert the first word to lower case.
            firstword = str.lower(words[0])

            # Parse the line,depending upon what type of entry it is.
            if firstword == OthInputFile.test_entry:
                # Check that there are at either 4 or 5 items in the line
                if not (len(words) == 4 or len(words) == 5):
                    raise ValueError(f"Invalid number of words in test line: {tmpline}")
                # Determine the number of words. If the number of words is 4
                # The we run an indefinite number of times. If the number
                # of words is 5, the we run a definite number of times dictated
                # by the last word.
                app = words[2]
                subtest = words[3]

                # Check that no slashes are in app or subtest name
                if "/" in app:
                    raise ValueError(
                        f"Invalid application name contains slashes in line: {tmpline}."
                    )
                if "/" in subtest:
                    raise ValueError(
                        f"Invalid test name contains slashes in line: {tmpline}."
                    )

                nm_iters = 1
                if len(words) == 5:
                    nm_iters = int(words[4])
                include_test = True
                # if app_filter is provided and the app is not in the selection, drop it
                if app_filter and not any(re.search(patt, app) for patt in app_filter):
                    oh.log_debug(
                        f"Dropping app.subtest {app}.{subtest} due to runtests.py --app-filter argument."
                    )
                    include_test = False
                # if test_filter is provided and the test is not in the selection, drop it
                if test_filter and not any(
                    re.search(patt, subtest) for patt in test_filter
                ):
                    oh.log_debug(
                        f"Dropping app.subtest {app}.{subtest} due to runtests.py --test-filter argument."
                    )
                    include_test = False
                # if all checks have passed, add the test
                if include_test:
                    # Add nm_iters parallel copies of the same test
                    for _i in range(nm_iters):
                        self.__tests.append((app, subtest))
            elif firstword == OthInputFile.include_entry:
                if len(words) == 2:
                    self.__read_file(words[1])
                else:
                    raise ValueError(
                        f"Invalid number of words in include line: {tmpline}"
                    )
            else:
                raise ValueError(f"Invalid line in harness input file: {tmpline}.")

    def __is_comment_line(self, word):
        return word[0] == OthInputFile.comment_line_entry

    def get_tests(self):
        return self.__tests
