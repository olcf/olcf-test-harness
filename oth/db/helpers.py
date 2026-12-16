"""Derive run information from its recorded events."""

from datetime import datetime, timedelta
from typing import Optional, Sequence, Tuple

from .schema import Completion, Event, EventName, EventState, FinalState

_ACTIVITY = {
    (EventName.BUILD, EventState.STARTED): "BUILDING",
    (EventName.BUILD, EventState.SUCCESSFUL): "BUILT",
    (EventName.SUBMIT, EventState.STARTED): "SUBMITTING",
    (EventName.SUBMIT, EventState.SUCCESSFUL): "SUBMITTED",
    (EventName.EXECUTE, EventState.STARTED): "EXECUTING",
    (EventName.EXECUTE, EventState.SUCCESSFUL): "EXECUTED",
    (EventName.CHECK, EventState.STARTED): "CHECKING",
}


def run_status(
    events: Sequence[Event], completion: Optional[Completion] = None
) -> Tuple[str, bool]:
    """Return the status label and whether the run is finished.

    The completion, when there is one, is the record of how the run ended and
    decides the status. Without it the status is derived from the events, which
    must be in the order they occurred. The check decides when it has ended, with
    a successful or a failed event. Otherwise the first failed event decides.
    Either marks the run as finished.
    """
    if completion is not None:
        return completion.final_state.value, True

    ended = [(e.name, final_state_of(e)) for e in events]
    states = [(name, s) for name, s in ended if s is not None]
    deciding = [s for name, s in states if name is EventName.CHECK] or [
        s for _, s in states
    ]
    if deciding:
        return deciding[0].value, True

    if not events:
        return "CREATED", False
    last: Event = events[-1]
    return _ACTIVITY[(last.name, last.state)], False


def run_time(events: Sequence[Event], now: datetime) -> Optional[timedelta]:
    """How long the run has executed and checked, or None if it has not started
    to execute.

    The time starts with the EXECUTE STARTED event. It ends with the CHECK event
    that is SUCCESSFUL or FAILED, or with an EXECUTE event that FAILED, and until
    then it runs up to `now`."""
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    for event in events:
        if event.name is EventName.EXECUTE and event.state is EventState.STARTED:
            start = event.time_utc
        elif (
            event.name is EventName.CHECK and event.state is not EventState.STARTED
        ) or (event.name is EventName.EXECUTE and event.state is EventState.FAILED):
            end = event.time_utc
    if start is None:
        return None
    return (now if end is None else end) - start


def job_id(events: Sequence[Event]) -> Optional[str]:
    """The scheduler job id recorded by the SUBMIT event, if any."""
    for event in events:
        if (
            event.name is EventName.SUBMIT
            and event.state is EventState.SUCCESSFUL
            and event.details
            and "job_id" in event.details
        ):
            return str(event.details["job_id"])
    return None


def final_state_of(event: Event) -> Optional[FinalState]:
    """The final state that this event ends a run in, or None if it does not.

    A failed event ends the run in the failed state of its name, and a completed
    check ends it as successful."""
    if event.state is EventState.FAILED:
        return FinalState(f"{event.name.value}_FAILED")
    if event.name is EventName.CHECK and event.state is EventState.SUCCESSFUL:
        return FinalState.SUCCESSFUL
    return None


def completion_of(
    event: Event, final_state: FinalState, submit: Optional[Event] = None
) -> Completion:
    """The completion that `event` ends a run with, in `final_state`.

    `submit` is the SUBMIT SUCCESSFUL event of the run, if there is one. It
    supplies the job id. The exit code is that of the event itself."""
    exit_code = (event.details or {}).get("exit_code")
    return Completion(
        event.run_id,
        final_state,
        time_utc=event.time_utc,
        job_id=None if submit is None else job_id([submit]),
        exit_code=exit_code if isinstance(exit_code, int) else None,
    )
