#! /usr/bin/env python3

import os

from oth.db.schema import uuid7
from oth.libraries.output_hub import oh

#
# The package provides utilities for the regression test harness.
#


########################################################################
# Returns a unique harnesss id string.
########################################################################
def unique_harness_id():
    # A UUID v7: it is the run id in the database, and it sorts by creation time
    return str(uuid7())


########################################################################
# Attempt to create symlink, skip if not possible.
########################################################################
def try_symlink(target, link_name):
    try:
        if not os.path.lexists(link_name):
            os.symlink(target, link_name)
    except Exception:
        # Not BaseException, so interrupts from the command line propagate.
        oh.log_warning(
            f"Failed to create symlink {link_name} to {target}.", exc_info=True
        )


########################################################################
# Set environment variables that control harness behavior.
########################################################################
def set_harness_environment(env_vars, override=False):
    for k in env_vars:
        envk = oth_variable_name_modification(k)
        v = env_vars[k]
        if envk in os.environ and not override:
            oh.log_info(envk + " is already set. Skipping.")
        else:
            os.environ[envk] = v


def oth_variable_name_modification(variable_name):
    """Transforms the variable name.

    Parameters
    ----------
    variable_name : str
        The name of the variable to be transformed.

    Returns
    -------
    str:
        The transformed variable name.
    """
    new_var_name = "OTHCTL_" + str.upper(variable_name)
    return new_var_name
