import subprocess
from datetime import datetime, timezone
from typing import List, Optional

from oth.config import get_config
from oth.libraries.output_hub import oh

from .base import BaseScheduler, JobState, JobStatus, SchedulerJob

_PENDING = {"PENDING", "CONFIGURING", "REQUEUED", "REQUEUE_HOLD", "RESV_DEL_HOLD"}
_RUNNING = {"RUNNING", "COMPLETING", "SUSPENDED", "RESIZING", "SIGNALING", "STAGE_OUT"}
_FAILED = {
    "FAILED",
    "TIMEOUT",
    "CANCELLED",
    "NODE_FAIL",
    "OUT_OF_MEMORY",
    "BOOT_FAIL",
    "DEADLINE",
    "PREEMPTED",
    "REVOKED",
}


def parse_job_state(output: str) -> Optional[JobStatus]:
    """The status from the first line of ``squeue -o %T`` or ``sacct -P -o State,ExitCode,End``."""
    for line in output.splitlines():
        columns = line.split("|")

        # state
        words = columns[0].split()
        if not words:
            continue
        state = words[0].upper()
        # exit code
        try:
            exit_code = int(columns[1].split(":")[0])
        except (IndexError, ValueError):
            exit_code = None
        # end time
        try:
            end_time = datetime.strptime(
                columns[2].strip(), "%Y-%m-%dT%H:%M:%S"
            ).astimezone(timezone.utc)
        except (IndexError, ValueError):
            end_time = None

        if state == "COMPLETED":
            return JobStatus(JobState.COMPLETED, state, exit_code, end_time)
        if state in _FAILED:
            return JobStatus(JobState.FAILED, state, exit_code, end_time)
        if state in _PENDING:
            return JobStatus(JobState.PENDING, state)
        if state in _RUNNING:
            return JobStatus(JobState.RUNNING, state)
        return JobStatus(JobState.UNKNOWN, state)

    return None


class Slurm(BaseScheduler):
    """Slurm scheduler class."""

    name: str = "Slurm"
    submit_executable: str = "sbatch"

    def submit_job(self, job: SchedulerJob) -> int:

        oh.log_info(
            f"Submitting job from Slurm class using batchfilename {job.batch_script}"
        )

        self._setup_job_env()

        submit_cmd: List[str] = [self.submit_executable]

        if get_config().submit_queue:
            submit_cmd.extend(["-p", str(get_config().submit_queue)])
        elif get_config().batch_queue:
            submit_cmd.extend(["-p", str(get_config().batch_queue)])

        if get_config().submit_args:
            submit_cmd.extend(str(get_config().submit_args).split())

        if get_config().submit_acct:
            submit_cmd.extend(["-A", str(get_config().submit_acct)])
        elif get_config().project_id:
            submit_cmd.extend(["-A", str(get_config().project_id)])

        submit_cmd.append(job.batch_script)

        oh.log_info(" ".join(submit_cmd))

        with open(self.submit_stdout_file, "w") as stdout, open(
            self.submit_stderr_file, "w"
        ) as stderr:
            result = subprocess.run(
                submit_cmd, stdout=stdout, stderr=stderr, check=False
            )

        with open(self.submit_stdout_file) as submit_stdout:
            records = submit_stdout.readlines()

        if result.returncode == 0:
            job_id_search = self.job_id_regex.search(records[0])
            if job_id_search:
                job.id = job_id_search.group(0)
                oh.print(f"SLURM JobID = {job.id}")
        else:
            with open(self.submit_stderr_file) as submit_stderr:
                oh.log_critical(submit_stderr.read())

        return result.returncode

    def get_job_status(self, job_id: str) -> JobStatus:
        # squeue knows the jobs that are queued or running, sacct also finished ones
        queries = (
            ["sacct", "-n", "-X", "-P", "-j", job_id, "-o", "State,ExitCode,End"],
            ["squeue", "-h", "-j", job_id, "-o", "%T"],
        )
        for query in queries:
            output = self._query(query)
            status = parse_job_state(output) if output else None
            if status is not None:
                return status
        return JobStatus(JobState.UNKNOWN)
