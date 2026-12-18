from typing import Optional

from .helpers import job_id, run_status, run_walltime
from .hub import DBHub
from .schema import Completion, Event, EventName, EventState, FinalState, Metrics, Run

_hub: Optional[DBHub] = None


def get_db_hub() -> DBHub:
    """The shared hub, created on first use so importing `oth.db` has no side effects.

    It is built from the config as it is at that moment."""
    global _hub
    if _hub is None:
        _hub = DBHub()
    return _hub


__all__ = [
    "Completion",
    "Event",
    "EventName",
    "EventState",
    "FinalState",
    "Metrics",
    "Run",
    "get_db_hub",
    "job_id",
    "run_status",
    "run_walltime",
]
