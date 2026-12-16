#!/usr/bin/env python3

"""Utility functions for linux operating systems."""

import os
import re
import shlex
import stat
import subprocess
from pathlib import Path

from oth.libraries.output_hub import oh

try:
    from jinja2 import Template, TemplateError
except ImportError:
    pass


def make_batch_script_for_linux(a_machine):
    """Creates a batch script for Linux machines.

    Notes
    -----
    Raises an OSError exception if unable to read batch template file.
    Raises an OSError exception if unable to write batch file.

    Parameters
    ----------
    a_machine : A machine object with a Linux operating system.

    Returns
    -------
    logical : bstatus
        If bstatus is True, then batch script was successfully created.
        If bstatus is False, then batch script wasn't successfully created.
    """
    if str(a_machine.test_config.get_use_batch_template()) == "0":
        oh.log_info(
            "use_batch_template = 0 is set in test configuration file, skipping batch script generation."
        )
        return True

    batch_template_file = a_machine.get_scheduler_template_file_name()
    if str(a_machine.test_config.get_run_local()) == "1":
        batch_template_file = batch_template_file.replace(
            a_machine.get_scheduler_type().lower(), "local"
        )

    # Log that our execution location.
    message = f"Making batch script for {a_machine.machine_name} using file {a_machine.get_scheduler_template_file_name()}."
    oh.log_info(message)

    bstatus = True

    batch_file_path = os.path.join(
        a_machine.apptest.get_path_to_runarchive(),
        a_machine.test_config.get_batch_file(),
    )

    message = f"The batch scheduler template file is {batch_template_file}."
    oh.log_info(message)

    if batch_template_file.endswith("x"):
        # Get batch job template lines
        try:
            with open(batch_template_file) as templatefileobj:
                templatelines = templatefileobj.readlines()
        except OSError as err:
            bstatus = False
            message = (
                f"Error opening batch template file '{batch_template_file}' for reading.\n"
                f"Handling error: {err}\n"
            )
            oh.log_critical(message)

        if bstatus:
            message = f"Completed reading lines of the batch template file {batch_template_file}."
            oh.log_info(message)

            # Create test batch job script in run archive directory
            try:
                with open(batch_file_path, "w") as batch_job:
                    # Replace all the wildcards in the batch job template with the values in
                    # the test config
                    test_replacements = a_machine.test_config.get_test_replacements()
                    for record in templatelines:
                        for replace_key, val in test_replacements.items():
                            re_tmp = re.compile(replace_key)
                            record = re_tmp.sub(val, record)
                        batch_job.write(record)
            except OSError as err:
                bstatus = False
                message = (
                    f"Error opening batch template file '{batch_file_path}' for writing.\n"
                    f"Handling error: {err}\n"
                )
                oh.log_critical(message)

            message = "Completed regex substitutions."
            oh.log_info(message)
    elif batch_template_file.endswith("j2"):
        try:
            tpl_text = Path(batch_template_file).read_text(encoding="utf-8")
            repl_dict = a_machine.test_config.get_test_replacements()
            rendered = Template(tpl_text).render(**repl_dict)
            Path(batch_file_path).write_text(rendered, encoding="utf-8")
            bstatus = True
        except FileNotFoundError as e:
            oh.log_critical(f"Template file not found: {e.filename}")
            bstatus = False
        except PermissionError as e:
            oh.log_critical(f"Permission denied accessing '{e.filename}'")
            bstatus = False
        except TemplateError as e:
            oh.log_critical(f"Jinja2 template/rendering failed: {e}")
            bstatus = False
        except OSError as e:
            oh.log_critical(f"I/O error while reading/writing files: {e}")
            bstatus = False
        except Exception as e:
            oh.log_critical(f"Unexpected failure: {e}", exc_info=True)
            bstatus = False

        message = "Completed regex substitutions."
        oh.log_info(message)
    else:
        bstatus = False
        oh.log_critical(
            f"Batch template file has unknown extension: {batch_template_file}."
        )

    return bstatus


def build_executable(a_machine, new_env):
    """Return the status of the build. Runs the build command.

    Parameters
    ----------
    a_machine : A machine object with a Linux operating system.

    new_env : A dictionary
        A dictionary of environmental variables to be passed to Popen.

    Returns
    -------
    int
        The value of the build command exit status.
    """
    # Update the build environment
    env_vars = a_machine.test_config.test_environment
    message = ""
    for e in env_vars:
        v = env_vars[e]
        eu = e.upper()
        # print("Setting env var", eu, "=", v)
        os.putenv(eu, v)
        message += f"Set build environment variable {eu}={v}\n"
    if new_env:
        for e in new_env:
            v = new_env[e]
            eu = e.upper()
            os.putenv(eu, v)
            message += f"Set build environment variable {eu}={v}\n"
    oh.log_info(message)

    # We get the command for bulding the binary.
    buildcmd = a_machine.test_config.get_build_command()
    message = f"The build command: {buildcmd}"
    oh.log_info(message)

    if a_machine.separate_build_stdio:
        build_std_out = "output_build.stdout.txt"
        build_std_err = "output_build.stderr.txt"
        with open(build_std_out, "w") as build_std_out, open(
            build_std_err, "w"
        ) as build_std_err:
            p = subprocess.Popen(
                buildcmd, shell=True, stdout=build_std_out, stderr=build_std_err
            )
            p.wait()
            build_exit_status = p.returncode
    else:
        build_out = "output_build.txt"
        with open(build_out, "w") as build_out:
            p = subprocess.Popen(
                buildcmd, shell=True, stdout=build_out, stderr=subprocess.STDOUT
            )
            p.wait()
            build_exit_status = p.returncode

    return build_exit_status


def submit_batch_script(a_machine, new_env):
    # Update the batch submission environment
    env_vars = a_machine.test_config.test_environment
    message = ""
    for e in env_vars:
        v = env_vars[e]
        eu = e.upper()
        os.putenv(eu, v)
        message += f"Set batch environment variable {eu}={v}\n"
    if new_env:
        for e in new_env:
            v = new_env[e]
            eu = e.upper()
            os.putenv(eu, v)
            message += f"Set batch environment variable {eu}={v}\n"
    oh.log_info(message)

    # Submit the test's batch script
    batch_script = a_machine.test_config.get_batch_file()
    submit_exit_value = a_machine.submit_to_scheduler(batch_script)

    message = f"Submitted batch script {batch_script} with exit status of {submit_exit_value}."
    return submit_exit_value


def run_local_script(a_machine):
    # Update the run-time environment
    env_vars = a_machine.test_config.test_environment
    message = ""
    for e in env_vars:
        v = env_vars[e]
        eu = e.upper()
        os.putenv(eu, v)
        message += f"Set batch environment variable {eu}={v}\n"
    oh.log_info(message)

    os.chdir(a_machine.apptest.get_path_to_runarchive())

    # Submit the test's batch script
    run_outfile = "output.txt"
    with open(run_outfile, "w") as run_stdout:
        exe_script = Path(
            a_machine.apptest.get_path_to_runarchive(),
            a_machine.test_config.get_batch_file(),
        )

        # Add +x permissions to exe_script
        exe_script_perms = exe_script.stat().st_mode
        exe_script.chmod(exe_script_perms | stat.S_IXUSR)

        p = subprocess.Popen(
            str(exe_script), stdout=run_stdout, stderr=subprocess.STDOUT
        )
        run_exit_value = p.wait()

    # Go back to scripts
    os.chdir(a_machine.apptest.get_path_to_scripts())

    oh.log_info(
        f"Finished running script {exe_script} with exit status of {run_exit_value}."
    )
    return run_exit_value


# -----------------------------------------------------
#                                                    -
# Private methods                                    -
#                                                    -
# -----------------------------------------------------


def _form_proper_command_line(path_to_scripts, command_line):
    args = shlex.split(command_line)
    proper_command = path_to_scripts
    for ip in range(len(args)):
        if ip == 0:
            proper_command = proper_command + "/" + args[0]
        else:
            proper_command = proper_command + " " + args[ip]
    return proper_command
