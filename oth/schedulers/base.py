import os
import re
import subprocess
from abc import ABC, abstractmethod
from enum import Enum
from typing import List, NamedTuple, Optional

from oth.libraries.output_hub import oh

# How long a query of the scheduler may take, in seconds
QUERY_TIMEOUT = 30


class JobState(Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


class JobStatus(NamedTuple):
    """The state of a job, and the scheduler's own word for it, if any."""

    state: JobState
    detail: str = ""
    exit_code: Optional[int] = None


class SchedulerJob:
    """Scheduler job class."""

    def __init__(
        self,
        batch_script: str,
        id: Optional[str] = None,  # noqa: A002
        name: Optional[str] = None,
    ):
        self.batch_script: str = batch_script
        self.id: Optional[str] = id
        self.name: Optional[str] = name


class BaseScheduler(ABC):
    """Base scheduler class."""

    name: str = "BaseScheduler"
    submit_executable: str = "echo"
    submit_stdout_file: str = "submit.out"
    submit_stderr_file: str = "submit.err"
    job_id_regex = re.compile(
        r"\d+"
    )  # Python 3.6 does not have a public type for a compiled regex

    def __init__(self, use_jinja2: bool = False):
        self._use_jinja2: bool = use_jinja2

    def _setup_job_env(self) -> None:
        if "SHLVL" in os.environ:
            # Fixes issue #181
            os.environ["SHLVL"] = "1"

    def _query(self, command: List[str]) -> Optional[str]:
        """The output of a scheduler query, or None when it cannot be run or fails."""
        try:
            # Python 3.6 has neither text= nor capture_output=
            result = subprocess.run(  # noqa: UP022
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,  # noqa: UP021
                timeout=QUERY_TIMEOUT,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as e:
            oh.log_warning(f"Cannot run {' '.join(command)}: {e}")
            return None
        if result.returncode != 0:
            oh.log_info(
                f"{' '.join(command)} returned {result.returncode}: "
                f"{result.stderr.strip()}"
            )
            return None
        return result.stdout

    def get_job_status(self, job_id: str) -> JobStatus:
        """The state of a job. Schedulers that cannot be queried say UNKNOWN."""
        return JobStatus(JobState.UNKNOWN)

    @property
    def batch_script_template_file(self) -> str:
        if self._use_jinja2:
            return f"{self.__class__.__name__.lower()}.template.j2"
        return f"{self.__class__.__name__.lower()}.template.x"

    @abstractmethod
    def submit_job(self, job: SchedulerJob) -> int:
        pass
