"""Submits the batch script of a test to a scheduler, or runs it locally."""

import stat
import subprocess
from pathlib import Path
from typing import Optional, Tuple

from oth.execution.environment import (
    applied_environment,
    job_environment,
    working_directory,
)
from oth.execution.run_context import RunContext
from oth.libraries.output_hub import oh
from oth.schedulers import BaseScheduler, SchedulerJob


def submit_batch_script(
    context: RunContext, scheduler: BaseScheduler
) -> Tuple[int, Optional[str]]:
    """Submits the batch script from the run archive.

    Returns the exit status of the submission, 0 on success, and the id that
    the scheduler gave the job.
    """
    oh.log_info("Submitting a batch script.")
    batch_script = context.test_config.batch_file
    job = SchedulerJob(batch_script)
    # The scheduler runs its command in the current directory and with the
    # environment of this process
    with working_directory(
        context.apptest.get_path_to_runarchive()
    ), applied_environment(job_environment(context.test_config)):
        status = scheduler.submit_job(job)

    if status == 0:
        oh.log_info(f"Successful batch script submission with exit status of {status}.")
    else:
        oh.log_critical(
            f"Unsuccessful batch script submission with exit status of {status}."
        )
    return status, job.id


def run_local_script(context: RunContext) -> int:
    """Runs the batch script in the run archive, without a scheduler.

    Returns the exit status of the script.
    """
    run_archive = Path(context.apptest.get_path_to_runarchive())
    script = run_archive / context.test_config.batch_file
    # Add +x permissions to the script
    script.chmod(script.stat().st_mode | stat.S_IXUSR)

    with (run_archive / "output.txt").open("w") as output:
        status = subprocess.call(
            [str(script)],
            stdout=output,
            stderr=subprocess.STDOUT,
            cwd=str(run_archive),
            env=job_environment(context.test_config),
        )
    oh.log_info(f"Finished running script {script} with exit status of {status}.")
    return status
