import json
import subprocess as sp
from typing import List

import yaml

from oth.libraries.output_hub import oh

from .base import BaseScheduler, SchedulerJob


class OPENSHIFT(BaseScheduler):
    """OPENSHIFT scheduler class"""

    name: str = "OPENSHIFT"
    submit_executable: str = "oc"

    def submit_job(self, job: SchedulerJob) -> int:
        oh.log_info(
            f"Submitting job from OPENSHIFT class using batchfilename {job.batch_script}"
        )

        submit_cmd: List[str] = [
            self.submit_executable,
            "apply",
            "-f",
            job.batch_script,
            "-o",
            "json",
        ]

        with open(self.submit_stdout_file, "w") as stdout, open(
            self.submit_stderr_file, "w"
        ) as stderr:
            result = sp.run(submit_cmd, stdout=stdout, stderr=stderr, check=False)

        if result.returncode == 0:
            with open(job.batch_script) as f:
                job_yaml = yaml.safe_load(f)
                job.name = job_yaml["metadata"]["name"]
                oh.print(f"OPENSHIFT JobName = {job.name}")
            #                job.id = 'K8S_JOB_ID'
            with open(self.submit_stdout_file) as f_stdout:
                cluster_response = json.load(f_stdout)
                job.id = cluster_response["metadata"]["uid"]
                oh.print(f"OPENSHIFT JobID = {job.id}")

        else:
            with open(self.submit_stderr_file) as submit_stderr:
                oh.log_critical(submit_stderr.read())

        return result.returncode
