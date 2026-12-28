import re
from pathlib import Path
from typing import List, Optional, Sequence, Tuple, Union

from oth.output_hub import oh

TEST_KEYWORD = "test"
INCLUDE_KEYWORD = "include"
COMMENT_PREFIX = "#"


def _matches_any(patterns: Optional[Sequence[str]], name: str) -> bool:
    """True if there are no patterns or any pattern matches the name."""
    return not patterns or any(re.search(patt, name) for patt in patterns)


class TestInputFile:
    """The (application, subtest) pairs listed in a harness input file."""

    def __init__(
        self,
        path: Optional[Union[str, Path]] = None,
        application_filter: Optional[Sequence[str]] = None,
        test_filter: Optional[Sequence[str]] = None,
        tests: Optional[List[Tuple[str, str]]] = None,
    ):
        self.tests: List[Tuple[str, str]] = []
        if tests is not None:
            # Explicit [application, test] pairs replace the input file.
            self.tests = tests
        elif path is not None:
            self._read_file(Path(path), application_filter, test_filter)
        else:
            raise ValueError("Either path or tests must be given.")

    def _read_file(
        self,
        path: Path,
        application_filter: Optional[Sequence[str]] = None,
        test_filter: Optional[Sequence[str]] = None,
    ) -> None:
        for line in path.read_text(encoding="utf-8").splitlines():
            words = line.split()

            # Skip blank and comment lines.
            if not words or line.startswith(COMMENT_PREFIX):
                continue

            keyword = words[0].lower()

            if keyword == TEST_KEYWORD:
                # "test = <app> <subtest> [<number of copies>]"
                if len(words) not in (4, 5):
                    raise ValueError(f"Invalid number of words in test line: {line}")
                app, subtest = words[2], words[3]
                copies = 1
                if len(words) == 5:
                    try:
                        copies = int(words[4])
                    except ValueError:
                        raise ValueError(
                            f"Invalid number of copies {words[4]!r} in test line: {line}"
                        ) from None
                    if copies < 1:
                        raise ValueError(
                            f"Number of copies must be >= 1 in test line: {line}"
                        )

                if "/" in app:
                    raise ValueError(
                        f"Invalid application name contains slashes in test line: {line}."
                    )
                if "/" in subtest:
                    raise ValueError(
                        f"Invalid test name contains slashes in test line: {line}."
                    )

                if not _matches_any(application_filter, app):
                    oh.log_debug(
                        f"Dropping app.subtest {app}.{subtest} due to application filter."
                    )
                    continue
                if not _matches_any(test_filter, subtest):
                    oh.log_debug(
                        f"Dropping app.subtest {app}.{subtest} due to test filter."
                    )
                    continue

                self.tests.extend([(app, subtest)] * copies)
            elif keyword == INCLUDE_KEYWORD:
                # "include <path>"
                if len(words) != 2:
                    raise ValueError(f"Invalid number of words in include line: {line}")
                self._read_file(Path(words[1]))
            else:
                raise ValueError(f"Invalid line in test input file: {line}.")
