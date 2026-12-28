#! /usr/bin/env python3
"""Utilities for the regression test harness."""

import os
from pathlib import Path

from oth.db.schema import uuid7
from oth.output_hub import oh


def unique_harness_id():
    """Return a unique harness id string.

    A UUID v7: it is the run id in the database, and it sorts by creation time.
    """
    return str(uuid7())


def try_symlink(target, link_name):
    """Create a symlink at link_name pointing to target; skip if not possible."""
    link = Path(link_name)
    try:
        # is_symlink() covers broken links, which exists() does not.
        if not (link.is_symlink() or link.exists()):
            link.symlink_to(target)
    except Exception:
        # Not BaseException, so interrupts from the command line propagate.
        oh.log_warning(
            f"Failed to create symlink {link_name} to {target}.", exc_info=True
        )


def set_harness_environment(env_vars, override=False):
    """Set environment variables that control harness behavior.

    Parameters
    ----------
    env_vars : dict
        Maps unmodified variable names to values.
    override : bool
        If True, replace variables that are already set.
    """
    for name, value in env_vars.items():
        env_name = oth_variable_name_modification(name)
        if env_name in os.environ and not override:
            oh.log_info(f"{env_name} is already set. Skipping.")
        else:
            os.environ[env_name] = value


def oth_variable_name_modification(variable_name):
    """Transform the variable name.

    Parameters
    ----------
    variable_name : str
        The name of the variable to be transformed.

    Returns
    -------
    str
        The transformed variable name.
    """
    return "OTHCTL_" + variable_name.upper()
