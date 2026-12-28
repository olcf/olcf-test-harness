"""The working directory and the environment that a test's commands run in."""

import contextlib
import os
from pathlib import Path
from typing import Dict, Iterator, Mapping, Union

from oth.libraries.output_hub import oh


def job_environment(test_config) -> Dict[str, str]:
    """The environment of this process plus the test's environment variables.

    The names of the test's variables are upper-cased. Hand the result to
    ``subprocess`` through ``env=``.
    """
    env = dict(os.environ)
    message = ""
    for name, value in test_config.environment.items():
        env[name.upper()] = value
        message += f"Set environment variable {name.upper()}={value}\n"
    oh.log_info(message)
    return env


@contextlib.contextmanager
def working_directory(path: Union[str, Path]) -> Iterator[None]:
    """Change to ``path``, and change back on exit."""
    previous = os.getcwd()
    os.chdir(str(path))
    try:
        yield
    finally:
        os.chdir(previous)


@contextlib.contextmanager
def applied_environment(env: Mapping[str, str]) -> Iterator[None]:
    """Make ``env`` the environment of this process, and restore it on exit.

    Only for code that reads ``os.environ`` itself, such as a scheduler.
    """
    previous = dict(os.environ)
    os.environ.update(env)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(previous)
