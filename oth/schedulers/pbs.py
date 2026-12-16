import subprocess
from typing import Optional

from oth.config import get_config
from oth.libraries.output_hub import oh

from .base import BaseScheduler, JobState, JobStatus, SchedulerJob

_PENDING = {"Q", "H", "W", "T", "S"}
_RUNNING = {"R", "E", "B"}
_FINISHED = {"F", "X"}


def parse_job_state(output: str) -> Optional[JobStatus]:
    """The status from the output of ``qstat -x -f``.

    A finished job completed when its Exit_status is 0. Without an exit status
    the outcome is not known."""
    fields = {}
    for line in output.splitlines():
        name, separator, value = line.partition("=")
        if separator:
            fields[name.strip()] = value.strip()
    state = fields.get("job_state", "").upper()
    if state in _PENDING:
        return JobStatus(JobState.PENDING, state)
    if state in _RUNNING:
        return JobStatus(JobState.RUNNING, state)
    if state in _FINISHED:
        exit_status = fields.get("Exit_status")
        if exit_status is None:
            return JobStatus(JobState.UNKNOWN, state)
        if exit_status == "0":
            return JobStatus(JobState.COMPLETED, state)
        return JobStatus(JobState.FAILED, f"Exit_status={exit_status}")
    return None


class PBS(BaseScheduler):
    """PBS scheduler class."""

    name: str = "PBS"
    submit_executable: str = "qsub"

    def submit_job(self, job: SchedulerJob) -> int:

        oh.log_info(
            f"Submitting job from PBS class using batchfilename {job.batch_script}"
        )

        submit_cmd = [self.submit_executable]

        if get_config().submit_queue:
            submit_cmd.extend(["-q", str(get_config().submit_queue)])
        elif get_config().batch_queue:
            submit_cmd.extend(["-q", str(get_config().batch_queue)])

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
                oh.print(f"PBS JobID = {job.id}")
        else:
            with open(self.submit_stderr_file) as submit_stderr:
                oh.log_critical(submit_stderr.read())

        return result.returncode

    def get_job_status(self, job_id: str) -> JobStatus:
        output = self._query(["qstat", "-x", "-f", job_id])
        return (parse_job_state(output) if output else None) or JobStatus(
            JobState.UNKNOWN
        )
