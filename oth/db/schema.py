import json
import os
import re
import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Iterable, List, Optional, Union
from uuid import UUID

# Maximum field lengths in characters
MAX_APPLICATION_LENGTH: int = 255
MAX_TEST_LENGTH: int = 255
MAX_PATH_LENGTH: int = 2048
MAX_SCHEDULER_LENGTH: int = 255
MAX_SCHEDULER_ACCOUNT_LENGTH: int = 255
MAX_USER_LENGTH: int = 255
MAX_HOST_LENGTH: int = 255
MAX_MACHINE_LENGTH: int = 255
MAX_RUN_TAG_LENGTH: int = 255
MAX_JOB_ID_LENGTH: int = 255

# Python 3.6 does not have a public type for a compiled regex
_RFC3339_UTC = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(Z|\+00:00)$",
    re.IGNORECASE,
)


def to_utc_datetime(value: Union[datetime, str]) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("naive datetime has no timezone information")

        return value.astimezone(timezone.utc)

    if isinstance(value, str):
        # Python 3.6 does not have a public type for a regex match
        match = _RFC3339_UTC.match(value)
        if not match:
            raise ValueError(
                "expected an RFC 3339 UTC timestamp, e.g. '2024-01-02T03:04:05.123Z'"
            )

        date_part, fraction, _ = match.groups()
        timestamp = date_part + (("." + fraction) if fraction else "")

        result: datetime = datetime.strptime(  # noqa: DTZ007
            timestamp,
            "%Y-%m-%dT%H:%M:%S.%f" if fraction else "%Y-%m-%dT%H:%M:%S",
        )

        return result.replace(tzinfo=timezone.utc)

    raise TypeError("value must be a datetime or a string")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _check_length(field: str, value: str, maximum: int) -> None:
    if len(value) > maximum:
        raise ValueError(f"{field!r} is {len(value)} characters, maximum is {maximum}")


def uuid7() -> UUID:
    """A version 7 UUID (RFC 9562): a 48-bit Unix millisecond timestamp followed
    by random bits, so that UUIDs sort by creation time.

    Written here because ``uuid.uuid7`` only exists in Python 3.14 and later.
    UUIDs created within the same millisecond are not ordered among themselves.
    """
    unix_ms: int = int(time.time() * 1000)
    if not 0 <= unix_ms < (1 << 48):
        # Masking would wrap to a wrong time, and the UUIDs would no longer sort
        raise ValueError(f"time {unix_ms} ms does not fit in 48 bits")

    value: int = unix_ms << 80
    value |= int.from_bytes(os.urandom(10), "big")  # 80 random bits
    value &= ~(0xF << 76)
    value |= 0x7 << 76  # version
    value &= ~(0x3 << 62)
    value |= 0x2 << 62  # variant 10
    return UUID(int=value)


def _optional_text(field: str, value: Optional[str], maximum: int) -> Optional[str]:
    """Validate an optional string field. An empty string is the same as None."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{field} must be a string")
    _check_length(field, value, maximum)
    return value or None


def _to_uuid(value: Union[UUID, str]) -> UUID:
    if isinstance(value, UUID):
        return value
    if isinstance(value, str):
        return UUID(value)
    raise TypeError("run_id must be a UUID or a string")


def to_utc_rfc3339_str(timestamp: datetime) -> str:
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("naive datetime has no timezone information")

    return timestamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class _Record(ABC):
    """Base class for all canonical stream records."""

    run_id: UUID
    time_utc: datetime

    @abstractmethod
    def as_dict(self) -> dict:
        """The canonical record, with JSON-serializable values."""

    def as_json(self) -> str:
        return json.dumps(self.as_dict())

    def __str__(self) -> str:
        return self.as_json()

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.as_json()})"


def _resolve_time_utc(time_utc: Optional[Union[datetime, str]]) -> datetime:
    return _now() if time_utc is None else to_utc_datetime(time_utc)


def _required_text(field: str, value: str, maximum: int) -> str:
    """Validate a string field that must not be empty."""
    if not isinstance(value, str):
        raise TypeError(f"{field} must be a string")
    if not value:
        raise ValueError(f"{field} must not be empty")
    _check_length(field, value, maximum)
    return value


def _required_path(field: str, value: Union[Path, str]) -> Path:
    """An absolute path from a value that must not be empty. The text is checked
    before it is made a Path, because Path("") is the current directory."""
    if isinstance(value, str) and not value:
        raise ValueError(f"{field} must not be empty")
    return Path(value).absolute()


class Run(_Record):
    def __init__(
        self,
        application: str,
        test: str,
        path_to_test: Union[Path, str],
        path_to_run: Union[Path, str],
        path_to_build: Union[Path, str],
        launch_user: str,
        launch_host: str,
        machine: str,
        run_id: Optional[Union[UUID, str]] = None,
        time_utc: Optional[Union[datetime, str]] = None,
        run_tag: Optional[str] = None,
        scheduler: Optional[str] = None,
        scheduler_account: Optional[str] = None,
    ):
        self.run_id = uuid7() if run_id is None else _to_uuid(run_id)
        self.time_utc = _resolve_time_utc(time_utc)

        self.application: str = _required_text(
            "application", application, MAX_APPLICATION_LENGTH
        )
        self.test: str = _required_text("test", test, MAX_TEST_LENGTH)
        self.run_tag: Optional[str] = _optional_text(
            "run_tag", run_tag, MAX_RUN_TAG_LENGTH
        )

        self.path_to_test: Path = _required_path("path_to_test", path_to_test)
        self.path_to_run: Path = _required_path("path_to_run", path_to_run)
        self.path_to_build: Path = _required_path("path_to_build", path_to_build)
        _check_length("path_to_test", str(self.path_to_test), MAX_PATH_LENGTH)
        _check_length("path_to_run", str(self.path_to_run), MAX_PATH_LENGTH)
        _check_length("path_to_build", str(self.path_to_build), MAX_PATH_LENGTH)

        self.launch_user: str = _required_text(
            "launch_user", launch_user, MAX_USER_LENGTH
        )
        self.launch_host: str = _required_text(
            "launch_host", launch_host, MAX_HOST_LENGTH
        )
        self.machine: str = _required_text("machine", machine, MAX_MACHINE_LENGTH)

        self.scheduler: Optional[str] = _optional_text(
            "scheduler", scheduler, MAX_SCHEDULER_LENGTH
        )
        self.scheduler_account: Optional[str] = _optional_text(
            "scheduler_account", scheduler_account, MAX_SCHEDULER_ACCOUNT_LENGTH
        )

    def as_dict(self) -> dict:
        return {
            "run_id": str(self.run_id),
            "time_utc": to_utc_rfc3339_str(self.time_utc),
            "application": self.application,
            "test": self.test,
            "run_tag": self.run_tag,
            "path_to_test": str(self.path_to_test),
            "path_to_run": str(self.path_to_run),
            "path_to_build": str(self.path_to_build),
            "launch_user": self.launch_user,
            "launch_host": self.launch_host,
            "machine": self.machine,
            "scheduler": self.scheduler,
            "scheduler_account": self.scheduler_account,
        }


# Members are listed in the order in which events occur within a run.
class EventName(Enum):
    BUILD = "BUILD"
    SUBMIT = "SUBMIT"
    EXECUTE = "EXECUTE"
    CHECK = "CHECK"


class EventState(Enum):
    STARTED = "STARTED"
    SUCCESSFUL = "SUCCESSFUL"
    FAILED = "FAILED"


def _to_event_name(name: Union[EventName, str]) -> EventName:
    """Accept a member or its value; raises ValueError for an unknown name."""
    return EventName(name)


def _to_event_state(state: Union[EventState, str]) -> EventState:
    """Accept a member or its value; raises ValueError for an unknown state."""
    return EventState(state)


class Event(_Record):
    def __init__(
        self,
        run_id: Union[UUID, str],
        name: EventName,
        state: EventState,
        time_utc: Optional[Union[datetime, str]] = None,
        details: Optional[dict] = None,
    ):
        if not isinstance(name, EventName):
            raise TypeError("name must be an EventName")
        if not isinstance(state, EventState):
            raise TypeError("state must be an EventState")

        self.run_id = _to_uuid(run_id)
        self.time_utc = _resolve_time_utc(time_utc)
        self.name: EventName = name
        self.state: EventState = state
        if details is not None:
            if not isinstance(details, dict):
                raise TypeError("details must be a dict (a JSON object) or None")
            # Fail now, not inside a backend, if the details cannot be serialized
            json.dumps(details)
        self.details: Optional[dict] = details

    def as_dict(self) -> dict:
        return {
            "run_id": str(self.run_id),
            "time_utc": to_utc_rfc3339_str(self.time_utc),
            "name": self.name.value,
            "state": self.state.value,
            "details": self.details,
        }


class Metrics(_Record):
    def __init__(
        self,
        run_id: Union[UUID, str],
        metrics: dict,
        time_utc: Optional[Union[datetime, str]] = None,
    ):
        if not isinstance(metrics, dict):
            raise TypeError("metrics must be a dict (a JSON object)")
        # Fail now, not inside a backend, if the metrics cannot be serialized
        json.dumps(metrics)

        self.run_id = _to_uuid(run_id)
        self.time_utc = _resolve_time_utc(time_utc)
        self.metrics: dict = metrics

    def as_dict(self) -> dict:
        return {
            "run_id": str(self.run_id),
            "time_utc": to_utc_rfc3339_str(self.time_utc),
            "metrics": self.metrics,
        }


class FinalState(Enum):
    BUILD_FAILED = "BUILD_FAILED"
    SUBMIT_FAILED = "SUBMIT_FAILED"
    EXECUTE_FAILED = "EXECUTE_FAILED"
    CHECK_FAILED = "CHECK_FAILED"
    SUCCESSFUL = "SUCCESSFUL"


def _to_final_state(state: Union[FinalState, str]) -> FinalState:
    """Accept a member or its value; raises ValueError for an unknown state."""
    return FinalState(state)


class Completion(_Record):
    """The final state of a run. A run has at most one completion."""

    def __init__(
        self,
        run_id: Union[UUID, str],
        final_state: FinalState,
        time_utc: Optional[Union[datetime, str]] = None,
        job_id: Optional[str] = None,
        exit_code: Optional[int] = None,
    ):
        if not isinstance(final_state, FinalState):
            raise TypeError("final_state must be a FinalState")
        # bool is a subclass of int, but True is not an exit code
        if exit_code is not None and (
            not isinstance(exit_code, int) or isinstance(exit_code, bool)
        ):
            raise TypeError("exit_code must be an int or None")

        self.run_id = _to_uuid(run_id)
        self.time_utc = _resolve_time_utc(time_utc)
        self.final_state: FinalState = final_state
        self.job_id: Optional[str] = _optional_text("job_id", job_id, MAX_JOB_ID_LENGTH)
        self.exit_code: Optional[int] = exit_code

    def as_dict(self) -> dict:
        return {
            "run_id": str(self.run_id),
            "time_utc": to_utc_rfc3339_str(self.time_utc),
            "final_state": self.final_state.value,
            "job_id": self.job_id,
            "exit_code": self.exit_code,
        }


class DatabaseBackend(ABC):
    """A destination for the canonical streams.

    Each ``log_*`` method must raise ``DatabaseDuplicateRecordError`` if a record
    with the same natural key already exists, and must not modify any existing
    record when it does.

    A backend whose records can be read back sets ``IS_READABLE``.
    """

    IS_READABLE: bool = False

    @abstractmethod
    def log_run(self, run: Run) -> None:
        pass

    @abstractmethod
    def log_event(
        self,
        event: Event,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        pass

    @abstractmethod
    def log_metrics(
        self,
        metrics: Metrics,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        pass

    @abstractmethod
    def log_completion(
        self,
        completion: Completion,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        pass

    def get_run(self, run_id: Union[UUID, str]) -> Optional[Run]:
        """The run, or None if there is none."""
        return None

    def get_runs(
        self,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> List[Run]:
        """Runs that began within the inclusive time bounds, newest first.

        `start` is the lower bound and `end` is the upper bound, and `application`
        and `test` select runs by exact name. A filter that is None is not
        applied."""
        return []

    def get_events(self, run_id: Union[UUID, str]) -> List[Event]:
        """Every event of the run, in the order they occurred; empty if none."""
        return []

    def get_event(
        self,
        run_id: Union[UUID, str],
        name: Union[EventName, str],
        state: Union[EventState, str],
    ) -> Optional[Event]:
        """The event with this natural key, or None if there is none."""
        return None

    def get_metrics(self, run_id: Union[UUID, str]) -> Optional[Metrics]:
        """The metrics of the run, or None if there are none."""
        return None

    def get_completion(self, run_id: Union[UUID, str]) -> Optional[Completion]:
        """The completion of the run, or None if there is none."""
        return None


def sort_events(events: Iterable[Event]) -> List[Event]:
    """Order events by time, then by their place in a run, so ties are stable."""
    names: list = list(EventName)
    states: list = list(EventState)
    return sorted(
        events,
        key=lambda e: (e.time_utc, names.index(e.name), states.index(e.state)),
    )


class DatabaseError(Exception):
    """Base class for database errors."""


class DatabaseDuplicateRecordError(DatabaseError):
    def __init__(self, record: str, stream: str):
        super().__init__(
            f"database record {record!r} already exists in stream {stream!r}"
        )
        self.record: str = record
        self.stream: str = stream


class DatabaseRunNotFoundError(DatabaseError):
    def __init__(self, run_id: str):
        super().__init__(f"run {run_id!r} does not exist")
        self.run_id: str = run_id


class DatabaseCorruptedRecordError(DatabaseError):
    def __init__(self, location: str, reason: str):
        super().__init__(f"corrupted database record '{location}': {reason}")
        self.location: str = location
        self.reason: str = reason


class DatabaseWriteRejectedError(DatabaseError):
    def __init__(self, reason: str):
        super().__init__(f"Database write rejected: {reason}")
        self.reason: str = reason
