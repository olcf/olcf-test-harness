import subprocess
from typing import Optional

from oth.config import get_config
from oth.libraries.output_hub import oh

from .base import BaseScheduler, JobState, JobStatus, SchedulerJob

_STATES = {
    "PEND": JobState.PENDING,
    "PSUSP": JobState.PENDING,
    "WAIT": JobState.PENDING,
    "RUN": JobState.RUNNING,
    "USUSP": JobState.RUNNING,
    "SSUSP": JobState.RUNNING,
    "DONE": JobState.COMPLETED,
    "EXIT": JobState.FAILED,
}


def parse_job_state(output: str) -> Optional[JobStatus]:
    """The status from the first line of ``bjobs -noheader -o "stat"``."""
    for line in output.splitlines():
        words = line.split()
        if words:
            state = words[0].upper()
            return JobStatus(_STATES.get(state, JobState.UNKNOWN), state)
    return None


class LSF(BaseScheduler):
    """LSF scheduler class."""

    name: str = "LSF"
    submit_executable: str = "bsub"

    def submit_job(self, job: SchedulerJob) -> int:

        oh.log_info(
            f"Submitting job from LSF class using batchfilename {job.batch_script}"
        )

        submit_cmd = [self.submit_executable]

        if get_config().submit_queue:
            submit_cmd.extend(["-q", str(get_config().submit_queue)])
        elif get_config().batch_queue:
            submit_cmd.extend(["-q", str(get_config().batch_queue)])

        if get_config().submit_args:
            submit_cmd.extend(str(get_config().submit_args).split())

        if get_config().submit_acct:
            submit_cmd.extend(["-P", str(get_config().submit_acct)])
        elif get_config().project_id:
            submit_cmd.extend(["-P", str(get_config().project_id)])

        if get_config().lsf_submit_as_stdin == "0":
            submit_cmd.append(job.batch_script)

        oh.log_info(" ".join(submit_cmd))

        with open(self.submit_stdout_file, "w") as stdout, open(
            self.submit_stderr_file, "w"
        ) as stderr:
            if get_config().lsf_submit_as_stdin == "0":
                result = subprocess.run(
                    submit_cmd, stdout=stdout, stderr=stderr, check=False
                )
            else:
                with open(job.batch_script) as batch_script:
                    result = subprocess.run(
                        submit_cmd,
                        stdout=stdout,
                        stderr=stderr,
                        stdin=batch_script,
                        check=False,
                    )

        with open(self.submit_stdout_file) as submit_stdout:
            records = submit_stdout.readlines()

        if result.returncode == 0:
            job_id_search = self.job_id_regex.search(records[0])
            if job_id_search:
                job.id = job_id_search.group(0)
                oh.print(f"LSF JobID = {job.id}")
        else:
            with open(self.submit_stderr_file) as submit_stderr:
                oh.log_critical(submit_stderr.read())

        return result.returncode

    def get_job_status(self, job_id: str) -> JobStatus:
        output = self._query(["bjobs", "-noheader", "-o", "stat", job_id])
        return (parse_job_state(output) if output else None) or JobStatus(
            JobState.UNKNOWN
        )
