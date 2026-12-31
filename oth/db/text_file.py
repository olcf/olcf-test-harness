import json
import os
import shutil
from contextlib import suppress
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Callable, List, Optional, TypeVar, Union
from uuid import UUID

from oth.config import get_config
from oth.output_hub import oh

from .schema import (
    Completion,
    DatabaseBackend,
    DatabaseCorruptedRecordError,
    DatabaseDuplicateRecordError,
    DatabaseRunNotFoundError,
    Event,
    EventName,
    EventState,
    Metrics,
    Run,
    _to_event_name,
    _to_event_state,
    _to_final_state,
    _to_uuid,
    sort_events,
    to_utc_datetime,
)
from .sqlite import SQLiteDatabase

T = TypeVar("T")


class TextFileDatabase(DatabaseBackend):
    """Write-once, one-file-per-record backend.

    Layout, relative to the database directory::

        VERSION_<n>                            empty marker naming the version
        __records__/<prefix>/<run_id>/run.json                   the run
        __records__/<prefix>/<run_id>/events/<NAME>/<STATE>.json  one event
        __records__/<prefix>/<run_id>/metrics.json                the metrics
        __index_time_utc__/<UTC hour>/<run_id>   link to the run directory

    Every record is created with exclusive-create semantics at its final path and
    is never appended to, overwritten, or renamed.

    Because files are created in place, a process that dies mid-write can leave
    an empty or truncated file. Such a record is never repaired: a retry reports
    a duplicate. Reading such a record raises ``DatabaseCorruptedRecordError``.

    The prefix is the first two hex digits of the SHA-256 hash of the
    canonical run ID string.
    Run writes create the time index link before publishing the run record.

    Optionally, a finished run is moved into an SQLite file, ``__archive__.sqlite``
    in the database directory, when ``db_tf_sqlite_archive_enable`` is on.
    ``db_tf_sqlite_archive_when`` sets how soon a run is archived, and each setting
    includes the ones before it: ``manual`` archives when ``archive_run`` is called,
    ``read`` also when a finished run is read, and ``complete`` also when the
    completion is logged. The run is written to the archive in one transaction,
    and its files and time index link are deleted only after that commits, so a
    crash leaves the run in both places and a later archive finishes the job. A run
    without a completion is never archived, and nothing is written to a run after
    its completion. ``get_runs`` combines the archive and the files. Every other
    read asks the archive first and returns what it finds, and only reads the files
    when the archive has nothing. The archive is used whenever its file exists, even
    if archiving is not enabled.
    Writes never open the archive. The cost is that a second ``log_run`` for a run
    that is archived already is not found to be a duplicate, as its files are gone.
    """

    IS_READABLE: bool = True

    TFD_VERSION: int = 1

    # The version is recorded by the name of an empty marker file, e.g. VERSION_1
    _VERSION_PREFIX: str = "VERSION_"

    _RECORDS_DIR: str = "__records__"
    _RUN_FILE: str = "run.json"
    _METRICS_FILE: str = "metrics.json"
    _COMPLETION_FILE: str = "completion.json"
    _EVENTS_DIR: str = "events"
    _TIME_INDEX: str = "__index_time_utc__"
    _ARCHIVE_FILE: str = "__archive__.sqlite"
    _ENCODING: str = "utf-8"
    _EVENT_NAMES = {name.value: name for name in EventName}
    _EVENT_FILES = {f"{state.value}.json": state for state in EventState}

    # ------------------------------------------------------------------ setup

    def __init__(self):
        self.path: Path = Path(get_config().db_tf_path)
        self.path.mkdir(parents=True, exist_ok=True)

        self._check_tfd_version()

        config = get_config()
        enabled: bool = config.db_tf_sqlite_archive_enable == "1"
        when: str = config.db_tf_sqlite_archive_when
        self._archive_on_complete: bool = enabled and when == "complete"
        self._archive_on_read: bool = enabled and when in ("read", "complete")
        self._archive_enabled: bool = enabled
        # Opened when it is needed, since opening it runs SQL
        self._archive_path: Path = self.path / self._ARCHIVE_FILE
        self._archive: Optional[SQLiteDatabase] = None
        oh.log_debug(
            f"Text file database ready at {self.path} (version {self.TFD_VERSION})"
        )

    def _check_tfd_version(self) -> None:
        """Create the version marker if absent; refuse a database of another version.

        Creating an empty file is a single atomic step, so there is no window in
        which another process can see a half-written version."""
        marker: str = f"{self._VERSION_PREFIX}{self.TFD_VERSION}"
        try:
            self._write_new(self.path.joinpath(marker), "")
        except FileExistsError:
            created = False
        else:
            created = True

        # Also catches a marker that another process created with another version
        found: list = sorted(
            p.name[len(self._VERSION_PREFIX) :]
            for p in self.path.glob(f"{self._VERSION_PREFIX}*")
        )
        if found != [str(self.TFD_VERSION)]:
            raise ValueError(
                f"supported TFD version is {self.TFD_VERSION!r}, "
                f"'{self.path}' is version {', '.join(found)!r}"
            )
        if created:
            oh.log_info(
                f"Initialized text file database at {self.path} "
                f"(version {self.TFD_VERSION})"
            )

    @classmethod
    def _run_prefix(cls, run_id: str) -> str:
        return sha256(run_id.encode(cls._ENCODING)).hexdigest()[:2]

    def _run_path(self, run_id: str) -> Path:
        return self.path / self._RECORDS_DIR / self._run_prefix(run_id) / run_id

    def _event_path(self, run_id: str, name: EventName, state: EventState) -> Path:
        return self._run_path(run_id).joinpath(
            self._EVENTS_DIR, name.value, f"{state.value}.json"
        )

    def _require_run(self, run_id: str) -> Path:
        """Return the run directory; the run exists once its run.json does."""
        run_path: Path = self._run_path(run_id)
        if not run_path.joinpath(self._RUN_FILE).is_file():
            raise DatabaseRunNotFoundError(run_id)
        return run_path

    def _open_archive(self) -> Optional[SQLiteDatabase]:
        """The SQLite archive, or None if no run has been archived yet.

        The archive file is created by the first run that is archived. Until then
        there is nothing to read, so None is returned without running any SQL."""
        if self._archive is None and self._archive_path.exists():
            self._archive = SQLiteDatabase(self._archive_path)
        return self._archive

    @classmethod
    def _write_new(cls, path: Path, content: str) -> None:
        """Create `path` with `content`; raises FileExistsError if it exists."""
        with open(path, "x", encoding=cls._ENCODING) as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())

    @classmethod
    def _create(
        cls, path: Path, content: str, record_json: Callable[[], str], stream: str
    ) -> None:
        try:
            cls._write_new(path, content)
        except FileExistsError:
            raise DatabaseDuplicateRecordError(record_json(), stream) from None
        oh.log_debug(f"Text file database stored a {stream} record at {path}")

    @classmethod
    def _read_record(cls, path: Path) -> Optional[dict]:
        """The JSON object in `path`, None if there is no file.

        An empty or truncated file is left by a process that died mid-write."""
        try:
            text: str = path.read_text(encoding=cls._ENCODING)
        except FileNotFoundError:
            return None
        try:
            record = json.loads(text)
        except ValueError as e:
            raise DatabaseCorruptedRecordError(str(path), str(e)) from e
        if not isinstance(record, dict):
            raise DatabaseCorruptedRecordError(str(path), "not a JSON object")
        return record

    @classmethod
    def _load(cls, path: Path, build: Callable[[dict], T]) -> Optional[T]:
        """Build an object from the record in `path`, None if there is no file.

        A record that parses but does not describe a valid object is corrupt."""
        record: Optional[dict] = cls._read_record(path)
        if record is None:
            return None
        try:
            return build(record)
        except (ValueError, KeyError, TypeError) as e:
            raise DatabaseCorruptedRecordError(
                str(path), f"{type(e).__name__}: {e}"
            ) from e

    @staticmethod
    def _hour(moment: datetime) -> str:
        utc = to_utc_datetime(moment)
        return f"{utc.year:04d}-{utc.month:02d}-{utc.day:02d}T{utc.hour:02d}"

    @staticmethod
    def _sync_directory(path: Path) -> None:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def _index_run(self, run: Run) -> None:
        run_id = str(run.run_id)
        # The hour bucket is two directories below the database root.
        target = Path("..") / ".." / self._run_path(run_id).relative_to(self.path)
        bucket = self.path / self._TIME_INDEX / self._hour(run.time_utc)
        bucket.mkdir(parents=True, exist_ok=True)
        # A concurrent writer or an earlier attempt may have created this entry.
        with suppress(FileExistsError):
            (bucket / run_id).symlink_to(target)
        self._sync_directory(bucket)
        self._sync_directory(bucket.parent)
        self._sync_directory(self.path)

    def log_run(self, run: Run) -> None:
        record: dict = run.as_dict()
        run_path: Path = self._run_path(record["run_id"])
        run_file: Path = run_path / self._RUN_FILE

        # The run exists only once run.json does, so the duplicate check is on
        # run.json. If a previous call died after mkdir, a retry still succeeds.
        run_path.mkdir(parents=True, exist_ok=True)
        try:
            run_file.lstat()
        except FileNotFoundError:
            pass
        else:
            raise DatabaseDuplicateRecordError(run.as_json(), "runs")

        # Publish the index link first. A failed write may leave a link whose
        # run has no run.json, which queries skip.
        self._sync_directory(run_path.parent)
        self._sync_directory(run_path.parent.parent)
        self._index_run(run)
        self._create(
            run_file,
            json.dumps(record, indent=2),
            run.as_json,
            "runs",
        )

    def log_event(
        self,
        event: Event,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        record: dict = event.as_dict()
        run_path: Path = self._require_run(record["run_id"])

        event_dir: Path = run_path.joinpath(self._EVENTS_DIR, record["name"])
        event_dir.mkdir(parents=True, exist_ok=True)

        self._create(
            event_dir.joinpath(f"{record['state']}.json"),
            json.dumps(record, indent=2),
            event.as_json,
            "events",
        )

    def log_metrics(
        self,
        metrics: Metrics,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        record: dict = metrics.as_dict()
        run_path: Path = self._require_run(str(record.get("run_id")))

        self._create(
            run_path.joinpath(self._METRICS_FILE),
            json.dumps(record, indent=2),
            metrics.as_json,
            "metrics",
        )

    def log_completion(
        self,
        completion: Completion,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        record: dict = completion.as_dict()
        run_path: Path = self._require_run(record["run_id"])

        self._create(
            run_path.joinpath(self._COMPLETION_FILE),
            json.dumps(record, indent=2),
            completion.as_json,
            "completions",
        )
        if self._archive_on_complete:
            # The completion was just written, so it is not read again
            self.archive_run(record["run_id"], completion=completion)

    def archive_run(
        self,
        run_id: Union[UUID, str],
        run: Optional[Run] = None,
        completion: Optional[Completion] = None,
    ) -> None:
        """Move a finished run from the files to the archive. Does nothing for a run
        without a completion, which includes a run that is archived already.

        The run is written to the archive in one transaction, and only then are its
        files and time index link deleted, so a crash leaves it in both places and a
        later call finishes the job. The directories above the run are kept, since
        another process may be creating a run in them. A record that the caller has
        read already can be passed in, so that it is not read again.

        Raises ``ValueError`` if archiving is not enabled, and
        ``DatabaseCorruptedRecordError`` for a run that has a completion but no run
        record, or a record that cannot be read."""
        if not self._archive_enabled:
            raise ValueError(
                "archiving is not enabled: OTHCTL_DB_TF_SQLITE_ARCHIVE_ENABLE"
            )
        rid: str = str(_to_uuid(run_id))
        completion = completion or self._read_completion(rid)
        if completion is None:
            return
        run = run or self._read_run(rid)
        if run is None:
            raise DatabaseCorruptedRecordError(
                str(self._run_path(rid) / self._RUN_FILE),
                "the run has a completion but no run record",
            ) from DatabaseRunNotFoundError(rid)

        # The archive file is created here, by the first run that is archived
        if self._archive is None:
            self._archive = SQLiteDatabase(self._archive_path)
        self._archive.save_run(
            run, self._read_events(rid), self._read_metrics(rid), completion
        )
        with suppress(FileNotFoundError):
            shutil.rmtree(str(self._run_path(rid)))
        with suppress(FileNotFoundError):
            (self.path / self._TIME_INDEX / self._hour(run.time_utc) / rid).unlink()
        oh.log_debug(f"Text file database archived run {rid}")

    def _lookup(
        self,
        run_id: Union[UUID, str],
        from_archive: Callable[[SQLiteDatabase], T],
        from_files: Callable[[], T],
    ) -> T:
        """The archive's answer, else the files'. A run is archived whole, so an
        answer from the archive is the final one. If the archive is set to ``read``,
        a run found in the files is archived. A failure to do that is logged and not
        raised, so that it does not lose what the read found."""
        archive = self._open_archive()
        if archive is not None:
            answer = from_archive(archive)
            if answer is not None and answer != []:
                return answer

        answer = from_files()
        if self._archive_on_read and answer is not None and answer != []:
            try:
                self.archive_run(
                    run_id,
                    run=answer if isinstance(answer, Run) else None,
                    completion=answer if isinstance(answer, Completion) else None,
                )
            except Exception as e:
                oh.log_error(
                    f"Text file database could not archive run {run_id}: {e}",
                    exc_info=True,
                )
        return answer

    def get_run(self, run_id: Union[UUID, str]) -> Optional[Run]:
        return self._lookup(
            run_id,
            lambda archive: archive.get_run(run_id),
            lambda: self._read_run(run_id),
        )

    def get_runs(
        self,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> List[Run]:
        runs: List[Run] = []
        for run_id in self._indexed_run_ids(start, end):
            # None when a process died between making the directory and run.json
            run: Optional[Run] = self._read_run(run_id)
            if run is None:
                continue
            if start is not None and run.time_utc < start:
                continue
            if end is not None and run.time_utc > end:
                continue
            if application is not None and run.application != application:
                continue
            if test is not None and run.test != test:
                continue
            runs.append(run)

        # Archived runs have no files. A run in both places is on its way to the
        # archive, and the archive's record is the one kept.
        archive = self._open_archive()
        if archive is not None:
            archived = archive.get_runs(
                start=start, end=end, application=application, test=test
            )
            known = {str(run.run_id) for run in archived}
            runs = archived + [run for run in runs if str(run.run_id) not in known]

        # Run ids are not required to be UUID v7, so the names cannot give the order
        runs.sort(key=lambda r: (r.time_utc, str(r.run_id)), reverse=True)
        oh.log_debug(
            f"Text file database at {self.path} returned {len(runs)} runs "
            f"(start={start}, end={end}, application={application!r}, "
            f"test={test!r})"
        )
        return runs

    def get_event(
        self,
        run_id: Union[UUID, str],
        name: Union[EventName, str],
        state: Union[EventState, str],
    ) -> Optional[Event]:
        return self._lookup(
            run_id,
            lambda archive: archive.get_event(run_id, name, state),
            lambda: self._read_event(run_id, name, state),
        )

    def get_events(self, run_id: Union[UUID, str]) -> List[Event]:
        return self._lookup(
            run_id,
            lambda archive: archive.get_events(run_id),
            lambda: self._read_events(run_id),
        )

    def get_metrics(self, run_id: Union[UUID, str]) -> Optional[Metrics]:
        return self._lookup(
            run_id,
            lambda archive: archive.get_metrics(run_id),
            lambda: self._read_metrics(run_id),
        )

    def get_completion(self, run_id: Union[UUID, str]) -> Optional[Completion]:
        return self._lookup(
            run_id,
            lambda archive: archive.get_completion(run_id),
            lambda: self._read_completion(run_id),
        )

    # ------------------------------------------------------------- file reads

    @staticmethod
    def _list_names(path: Path) -> List[str]:
        try:
            return [entry.name for entry in path.iterdir()]
        except FileNotFoundError:
            return []

    def _read_run(self, run_id: Union[UUID, str]) -> Optional[Run]:
        rid: str = str(_to_uuid(run_id))
        return self._load(
            self._run_path(rid).joinpath(self._RUN_FILE),
            lambda r: Run(
                r["application"],
                r["test"],
                r["path_to_test"],
                r["path_to_run"],
                r["path_to_build"],
                r["launch_user"],
                r["launch_host"],
                r["machine"],
                run_id=rid,
                time_utc=r["time_utc"],
                run_tag=r.get("run_tag"),
                scheduler=r.get("scheduler"),
                scheduler_account=r.get("scheduler_account"),
            ),
        )

    def _indexed_run_ids(
        self,
        start: Optional[datetime],
        end: Optional[datetime],
    ) -> List[UUID]:
        """The ids of the runs in the time index, in the hours from start to end."""
        first = self._hour(start) if start is not None else None
        last = self._hour(end) if end is not None else None
        time_root = self.path / self._TIME_INDEX
        run_ids: List[UUID] = []
        for hour in self._list_names(time_root):
            if first is not None and hour < first:
                continue
            if last is not None and hour > last:
                continue
            for name in self._list_names(time_root / hour):
                try:
                    run_ids.append(UUID(name))
                except ValueError:
                    continue
        return run_ids

    def _read_event(
        self,
        run_id: Union[UUID, str],
        name: Union[EventName, str],
        state: Union[EventState, str],
    ) -> Optional[Event]:
        rid: str = str(_to_uuid(run_id))
        event_name: EventName = _to_event_name(name)
        event_state: EventState = _to_event_state(state)
        return self._load(
            self._event_path(rid, event_name, event_state),
            lambda r: Event(
                rid,
                event_name,
                event_state,
                time_utc=r["time_utc"],
                details=r.get("details"),
            ),
        )

    def _read_events(self, run_id: Union[UUID, str]) -> List[Event]:
        run_uuid = _to_uuid(run_id)
        event_root = self._run_path(str(run_uuid)).joinpath(self._EVENTS_DIR)
        events: List[Event] = []
        for directory in self._list_names(event_root):
            name = self._EVENT_NAMES.get(directory)
            if name is None:
                continue
            for filename in self._list_names(event_root / directory):
                state = self._EVENT_FILES.get(filename)
                if state is None:
                    continue
                event = self._read_event(run_uuid, name, state)
                if event is not None:
                    events.append(event)
        oh.log_debug(
            f"Text file database at {self.path} found {len(events)} events for run {run_id}"
        )
        return sort_events(events)

    def _read_metrics(self, run_id: Union[UUID, str]) -> Optional[Metrics]:
        rid: str = str(_to_uuid(run_id))
        return self._load(
            self._run_path(rid).joinpath(self._METRICS_FILE),
            lambda r: Metrics(rid, r["metrics"], time_utc=r["time_utc"]),
        )

    def _read_completion(self, run_id: Union[UUID, str]) -> Optional[Completion]:
        rid: str = str(_to_uuid(run_id))
        return self._load(
            self._run_path(rid).joinpath(self._COMPLETION_FILE),
            lambda r: Completion(
                rid,
                _to_final_state(r["final_state"]),
                time_utc=r["time_utc"],
                job_id=r.get("job_id"),
                exit_code=r.get("exit_code"),
            ),
        )
