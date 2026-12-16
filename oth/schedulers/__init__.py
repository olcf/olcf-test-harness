from typing import Optional

from oth.libraries.output_hub import oh

from .base import BaseScheduler, SchedulerJob
from .k8s import K8S
from .lsf import LSF
from .openshift import OPENSHIFT
from .pbs import PBS
from .slurm import Slurm


def create_scheduler(_type: str, use_jinja2=False) -> BaseScheduler:
    scheduler: Optional[BaseScheduler] = None

    if _type.upper() == "LSF":
        scheduler = LSF(use_jinja2)
    elif _type.upper() == "SLURM":
        scheduler = Slurm(use_jinja2)
    elif _type.upper() == "PBS":
        scheduler = PBS(use_jinja2)
    elif _type.upper() == "K8S":
        scheduler = K8S(use_jinja2)
    elif _type.upper() == "OPENSHIFT":
        scheduler = OPENSHIFT(use_jinja2)
    else:
        oh.log_critical("Scheduler not supported. Good bye!")
        raise TypeError(f"scheduler type {_type} is not supported")

    return scheduler


__all__ = [
    "SchedulerJob",
    "create_scheduler",
]
