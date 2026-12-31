"""Builds, submits, and/or checks one instance of an application test."""

import getpass
import os
import shutil
import socket
from pathlib import Path
from uuid import UUID

# Harness imports
from oth.config import get_config
from oth.db import Event, EventName, EventState, Run, get_db_hub
from oth.db import job_id as job_id_of_events
from oth.execution.batch_script import write_batch_script
from oth.execution.builder import Builder
from oth.execution.jobs import run_local_script, submit_batch_script
from oth.execution.run_context import RunContext
from oth.libraries import event_files, oth_utilities
from oth.libraries.apptest import AppTest
from oth.libraries.check_run import check_apptest
from oth.libraries.layout_of_apps_directory import AppTestLayout as Layout
from oth.output_hub import oh
from oth.schedulers import create_scheduler


def run_actions(
    apptest,
    run_id,
    actions,
    separate_build_stdio=False,
    new_run=False,
    reuse_first_build=False,
):
    """
    Generates and executes scripts to build, submit, and check a test,
    as selected by actions. Returns the exit value of each action.

    """
    ra_dir = apptest.get_path_to_runarchive()
    db = get_db_hub()

    def log_event(event, application, test):
        db.log_event(event, application=application, test=test)
        event_files.write_event_file(event, ra_dir)

    context = RunContext.create(apptest, reuse_first_build)

    # If the test needs to be run in serial outside of the scheduler, do that now
    if context.run_local:
        actions["build"] = True
        actions["submit"] = False
        actions["run_local"] = True
        actions["check"] = True

    # A run is logged once, when it is created. Later invocations on the same
    # unique id, for example the check run by the batch script, only log events.
    if new_run:
        try:
            run = Run(
                application=apptest.get_name_of_application(),
                test=apptest.get_name_of_subtest(),
                path_to_test=apptest.get_path_to_test(),
                path_to_run=apptest.get_path_to_runarchive(),
                path_to_build=apptest.get_path_to_workspace_build(),
                launch_user=getpass.getuser(),
                launch_host=socket.gethostname(),
                machine=get_config().machine_name,
                run_id=run_id,
                run_tag=get_config().system_log_tag,
                scheduler=None if actions["run_local"] else get_config().scheduler_type,
                scheduler_account=None
                if actions["run_local"]
                else (get_config().submit_acct or get_config().acct_id),
            )
            # The event files of the run archive hold the run too
            event_files.remember_run(run)
            db.log_run(run)
        except ValueError as e:
            oh.log_error(f"The run is not logged to the database: {e}")

    # -----------------------------------------------------
    # In this section we build the binary.               -
    #                                                    -
    # -----------------------------------------------------
    build_exit_value = 0
    if actions["build"]:
        # Build the executable for this test
        scripts_dir = os.getcwd()
        log_event(
            Event(run_id, EventName.BUILD, EventState.STARTED),
            apptest.get_name_of_application(),
            apptest.get_name_of_subtest(),
        )
        try:
            build_exit_value = Builder(context, separate_build_stdio).build()
        except KeyboardInterrupt:
            oh.log_critical("Detected CTRL+C, aborting build.")
            os.chdir(scripts_dir)
            build_exit_value = 21
        except Exception as e:
            oh.log_critical(
                f"Exception generated during build, aborting test launch: {e}.",
                exc_info=True,
            )
            os.chdir(scripts_dir)
            build_exit_value = 1

        log_event(
            Event(
                run_id,
                EventName.BUILD,
                EventState.SUCCESSFUL if build_exit_value == 0 else EventState.FAILED,
            ),
            apptest.get_name_of_application(),
            apptest.get_name_of_subtest(),
        )
    # -----------------------------------------------------
    # In this section we submit the job.                 -
    #                                                    -
    # -----------------------------------------------------
    job_id = "0"
    submit_exit_value = 0
    run_exit_value = 0
    if actions["submit"] and (build_exit_value != 0):
        message = "No submit action due to prior failed build."
        oh.log_critical(message)
    elif actions["submit"] and (build_exit_value == 0):
        # The batch script gets the number of resubmissions still allowed as
        # {{max_submissions}}. -1 means no limit.
        max_resubmit = actions["max_resubmit"]
        context.set_max_submissions(max_resubmit)

        # Create the batch script
        scheduler = create_scheduler(
            get_config().scheduler_type, use_jinja2=context.use_jinja2
        )
        make_batch_script_status = write_batch_script(context, scheduler)

        # Submit the batch script
        if make_batch_script_status:
            # Submit the batch script
            oh.log_info(f"Submitting, resubmissions allowed: {max_resubmit}.")
            log_event(
                Event(run_id, EventName.SUBMIT, EventState.STARTED),
                apptest.get_name_of_application(),
                apptest.get_name_of_subtest(),
            )
            try:
                submit_exit_value, submitted_id = submit_batch_script(
                    context, scheduler
                )
            except BaseException:
                log_event(
                    Event(run_id, EventName.SUBMIT, EventState.FAILED),
                    apptest.get_name_of_application(),
                    apptest.get_name_of_subtest(),
                )
                raise

            if submit_exit_value == 0:
                job_id = submitted_id or "0"
                if job_id == "0":
                    message = "Submit error, failed to retrieve the job id."
                    oh.log_critical(message)
                    submit_exit_value = 1

            # The details of a successful submission holds the job id
            try:
                log_event(
                    Event(
                        run_id,
                        EventName.SUBMIT,
                        EventState.SUCCESSFUL
                        if submit_exit_value == 0
                        else EventState.FAILED,
                        details={"job_id": job_id} if submit_exit_value == 0 else None,
                    ),
                    apptest.get_name_of_application(),
                    apptest.get_name_of_subtest(),
                )
            except ValueError as e:
                oh.log_error(f"The submission is not logged to the database: {e}")
        else:
            submit_exit_value = 1
    elif actions["run_local"] and (build_exit_value == 0):
        # then run the job locally
        make_batch_script_status = write_batch_script(context)

        if make_batch_script_status:
            # run the batch script locally
            log_event(
                Event(run_id, EventName.EXECUTE, EventState.STARTED),
                apptest.get_name_of_application(),
                apptest.get_name_of_subtest(),
            )
            kill_file = apptest.get_path_to_kill_file()
            if not Path(kill_file).exists():
                with open(kill_file, "w") as kf:
                    kf.write("")
                message = f"The kill file '{kill_file}' has been created.\n"
                oh.log_info(message)
            try:
                run_exit_value = run_local_script(context)
            except BaseException:
                log_event(
                    Event(run_id, EventName.EXECUTE, EventState.FAILED),
                    apptest.get_name_of_application(),
                    apptest.get_name_of_subtest(),
                )
                raise
            log_event(
                Event(
                    run_id,
                    EventName.EXECUTE,
                    EventState.SUCCESSFUL if run_exit_value == 0 else EventState.FAILED,
                ),
                apptest.get_name_of_application(),
                apptest.get_name_of_subtest(),
            )

    # -----------------------------------------------------
    # In this section we check the the results.          -
    #                                                    -
    # -----------------------------------------------------
    check_exit_value = 0
    if actions["check"]:
        if not actions["submit"]:
            job_id = job_id_of_events(db.get_events(run_id)) or "0"
        if job_id != "0" or actions["run_local"]:
            check_exit_value = check_apptest(apptest)
        else:
            message = "Check error, failed to retrieve the job id."
            oh.log_critical(message)
            check_exit_value = 1

    exit_values = {
        "build": build_exit_value,
        "check": check_exit_value,
        "submit": submit_exit_value,
        "run_local": run_exit_value,
    }
    return exit_values


def run_test(
    app,
    test,
    build=False,
    submit=False,
    check=False,
    max_resubmit=0,
    unique_id=None,
    separate_build_stdio=False,
    reuse_build_from=None,
    reuse_first_build=False,
):
    """Builds, submits, and/or checks one instance of an application test.

    Besides going where all output goes, messages are written to the log
    file of the test instance, in its run archive.

    Parameters
    ----------
    app, test : str
        The names of the application and of the test.

    build, submit, check : bool
        The actions to perform. When none is selected, the test is built
        and submitted.

    max_resubmit : int
        How many more times the batch script may resubmit this test, given to
        it as {{max_submissions}}. 0 means none, -1 means no limit.

    unique_id : str
        The unique id of an existing test instance. A new instance is
        started by default.

    separate_build_stdio : bool
        Write the stdout and stderr of the build to separate files.

    reuse_build_from : str
        The build directory of an earlier run. This run uses it, and gives it
        to the runs that it resubmits, instead of building again.

    reuse_first_build : bool
        Give the build of this run to the runs that it resubmits.

    Returns
    -------
    int
        0 on success, otherwise the sum of the exit values of the actions.
    """
    # If none of the individual actions were specified, do 'build + submit'
    if not (build or submit or check):
        build = True
        submit = True

    # run_local is detected in run_actions later
    actions = {
        "build": build,
        "check": check,
        "submit": submit,
        "max_resubmit": max_resubmit,
        "run_local": False,
    }

    # Without a unique id this is a new run, which has to be logged to the database
    new_run = unique_id is None
    if unique_id is None:
        unique_id = oth_utilities.unique_harness_id()
        oh.log_info(f"Generated unique id: {unique_id}")
    else:
        # The unique id is the run id in the database, so it must be a UUID
        try:
            unique_id = str(UUID(unique_id))
        except ValueError:
            raise ValueError(f"unique id {unique_id!r} is not a UUID") from None
        oh.log_info(f"Using unique id: {unique_id}")

    scripts_dir = os.path.join(
        get_config().path_to_tests, app, test, Layout.test_scripts_dirname
    )

    # Building and submitting change the state of this process. Put it back
    # afterwards so that the caller and the next test are not affected.
    starting_dir = os.getcwd()
    starting_environ = dict(os.environ)
    apptest = AppTest(
        name_of_application=app,
        name_of_subtest=test,
        tag=unique_id,
        reuse_build_from=reuse_build_from,
    )

    # Besides the main log, this test instance has its own log file.
    with oh.log_to(apptest.path_to_logfile):
        try:
            # The test is built, submitted, and checked from its Scripts directory
            os.chdir(scripts_dir)

            #
            # Check for the existence of the file "kill_test".
            # If the file exists then we return
            # without building and submitting scripts.
            #
            if submit:
                kill_file = apptest.get_path_to_kill_file()
                if Path(kill_file).exists():
                    message = f"The kill file {kill_file} exists. It must be removed to run this test.\n"
                    message += "Stopping test cycle."
                    oh.log_critical(message)
                    runarchive_dir = apptest.get_path_to_runarchive()
                    shutil.rmtree(runarchive_dir, ignore_errors=True)
                    return 0

            # Create the run archive directory for this test instance
            ra_dir = apptest.create_test_runarchive()

            # Create the temporary workspace path for this test instance -- does not create build_dir
            apptest.create_test_workspace()

            build_dir = apptest.get_path_to_workspace_build()

            # Update environment with the paths to test directories
            apptest_env_vars = {
                "APP_SOURCE_DIR": apptest.get_path_to_source(),
                "TEST_SCRIPTS_DIR": scripts_dir,
                "TEST_BUILD_DIR": build_dir,
                "TEST_WORK_DIR": apptest.get_path_to_workspace_run(),
                "TEST_SOURCE_DIR": apptest.get_path_to_test_source(),
                "TEST_RUNARCHIVE_DIR": ra_dir,
            }
            oth_utilities.set_harness_environment(apptest_env_vars, override=True)

            exit_values = run_actions(
                apptest,
                unique_id,
                actions,
                separate_build_stdio,
                new_run,
                reuse_first_build,
            )

            exit_value = 0
            for action in ("build", "run_local", "submit", "check"):
                if actions[action]:
                    oh.log_info(f"{action} exit value = {exit_values[action]}")
                    exit_value += exit_values[action]
            return exit_value
        finally:
            os.chdir(starting_dir)
            os.environ.clear()
            os.environ.update(starting_environ)
