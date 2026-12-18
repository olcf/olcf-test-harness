from datetime import datetime, timezone

import pytest

from oth.schedulers import lsf, pbs, slurm
from oth.schedulers.base import JobState, JobStatus

FAILED = JobState.FAILED


# ---------------------------------------------------------------------------
# Slurm
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "output, state, detail",
    [
        ("RUNNING\n", JobState.RUNNING, "RUNNING"),
        ("PENDING\n", JobState.PENDING, "PENDING"),
        ("COMPLETING\n", JobState.RUNNING, "COMPLETING"),
        ("COMPLETED\n", JobState.COMPLETED, "COMPLETED"),
        ("TIMEOUT\n", FAILED, "TIMEOUT"),
        ("CANCELLED by 1234\n", FAILED, "CANCELLED"),
        ("NODE_FAIL\n", FAILED, "NODE_FAIL"),
        ("OUT_OF_MEMORY\n", FAILED, "OUT_OF_MEMORY"),
        ("SOMETHING_NEW\n", JobState.UNKNOWN, "SOMETHING_NEW"),
    ],
)
def test_slurm_job_state(output: str, state: JobState, detail: str) -> None:
    assert slurm.parse_job_state(output) == JobStatus(state, detail)


def test_slurm_job_state_without_a_line() -> None:
    assert slurm.parse_job_state("") is None
    assert slurm.parse_job_state("\n") is None


def test_slurm_job_state_reads_exit_code_and_end_time() -> None:
    status = slurm.parse_job_state("COMPLETED|0:0|2026-12-18T10:30:00\n")
    assert status is not None
    assert (status.state, status.exit_code) == (JobState.COMPLETED, 0)
    # sacct prints local time
    assert status.end_time == datetime(2026, 12, 18, 10, 30).astimezone(timezone.utc)

    failed = slurm.parse_job_state("FAILED|3:0|2026-12-18T10:30:00\n")
    assert failed is not None and failed.exit_code == 3


# ---------------------------------------------------------------------------
# LSF
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "output, state",
    [
        ("PEND\n", JobState.PENDING),
        ("RUN\n", JobState.RUNNING),
        ("DONE\n", JobState.COMPLETED),
        ("EXIT\n", FAILED),
        ("ZOMBI\n", JobState.UNKNOWN),
    ],
)
def test_lsf_job_state(output: str, state: JobState) -> None:
    assert lsf.parse_job_state(output).state is state  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# PBS
# ---------------------------------------------------------------------------


PBS_FINISHED = """Job Id: 123.server
    Job_Name = test
    job_state = F
    Exit_status = {}
"""


@pytest.mark.parametrize(
    "output, state",
    [
        ("    job_state = Q\n", JobState.PENDING),
        ("    job_state = R\n", JobState.RUNNING),
        (PBS_FINISHED.format(0), JobState.COMPLETED),
        (PBS_FINISHED.format(271), FAILED),
        ("    job_state = F\n", JobState.UNKNOWN),
    ],
)
def test_pbs_job_state(output: str, state: JobState) -> None:
    assert pbs.parse_job_state(output).state is state  # type: ignore[union-attr]


def test_pbs_job_state_without_a_state() -> None:
    assert pbs.parse_job_state("qstat: Unknown Job Id\n") is None
