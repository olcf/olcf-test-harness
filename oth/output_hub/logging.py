"""Logging part of the output hub."""

import logging as py_l
import sys
import threading
import traceback
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional

from .terminal import is_terminal

# Sentinel so configure() can tell "leave unchanged" from "set to None".
UNSET: Any = object()

LOGGER_NAME: str = "oth"

# The logger passes everything; each handler filters by its own level.
LOGGER_LEVEL: int = py_l.DEBUG

LOG_FORMAT: str = (
    "%(asctime)s.%(msecs)03d | %(levelname)-8s | "
    "%(module_name)s:%(funcName)s:%(lineno)d - %(message)s"
)
# In files the message starts on its own line so that messages line up.
FILE_LOG_FORMAT: str = LOG_FORMAT.replace(" - %(message)s", " >>>\n  %(message)s")
DATE_FORMAT: str = "%Y-%m-%d %H:%M:%S"

_GREEN, _CYAN, _RESET = "\033[32m", "\033[36m", "\033[0m"
COLOR_LOG_FORMAT: str = (
    f"{_GREEN}%(asctime)s.%(msecs)03d{_RESET} | "
    f"%(level_color)s%(levelname)-8s{_RESET} | "
    f"{_CYAN}%(module_name)s{_RESET}:{_CYAN}%(funcName)s{_RESET}:{_CYAN}%(lineno)d{_RESET} - "
    f"%(level_color)s%(message)s{_RESET}"
)
LEVEL_COLORS: Dict[int, str] = {
    py_l.DEBUG: "\033[34m\033[1m",  # blue, bold
    py_l.INFO: "\033[1m",  # bold
    py_l.WARNING: "\033[33m\033[1m",  # yellow, bold
    py_l.ERROR: "\033[31m\033[1m",  # red, bold
    py_l.CRITICAL: "\033[41m\033[1m",  # red background, bold
}

# Explicit because the locale is often C/POSIX (ASCII) on HPC systems.
FILE_ENCODING: str = "utf-8"

# logging.getLevelNamesMapping() needs Python 3.11, and getLevelName(name) is deprecated.
LEVELS: Dict[str, int] = {
    "NOTSET": py_l.NOTSET,
    "DEBUG": py_l.DEBUG,
    "INFO": py_l.INFO,
    "WARNING": py_l.WARNING,
    "ERROR": py_l.ERROR,
    "CRITICAL": py_l.CRITICAL,
}


def to_level(name: str) -> int:
    """The numeric level of a standard level name such as ``"info"``."""
    try:
        return LEVELS[name.upper()]
    except KeyError:
        raise ValueError(f"{name!r} is not a valid log level") from None


def level_name(level: int) -> str:
    return py_l.getLevelName(level)


class Formatter(py_l.Formatter):
    def __init__(self, colorize: bool = False, to_file: bool = False):
        if colorize:
            log_format = COLOR_LOG_FORMAT
        else:
            log_format = FILE_LOG_FORMAT if to_file else LOG_FORMAT
        super().__init__(log_format, DATE_FORMAT)

    def format(self, record: py_l.LogRecord) -> str:
        # records that did not come through Logger._log
        if not hasattr(record, "module_name"):
            record.module_name = record.module
        record.level_color = LEVEL_COLORS.get(record.levelno, "")
        return super().format(record)


class ThreadFilter(py_l.Filter):
    def __init__(self, thread_id: int):
        super().__init__()
        self._thread_id = thread_id

    def filter(self, record: py_l.LogRecord) -> bool:
        return record.thread == self._thread_id


class Logger:
    """Logs to the console and optionally a log file; see ``log_to`` for temporary files.

    Pass ``exc_info=True`` inside an ``except`` block to append the traceback."""

    def __init__(
        self,
        *args,
        log_file: Optional[str] = None,
        console_log_level: str = "WARNING",
        file_log_level: str = "WARNING",
        **kwargs,
    ):
        super().__init__(*args, **kwargs)

        self._logger: py_l.Logger = py_l.getLogger(LOGGER_NAME)
        self._logger.setLevel(LOGGER_LEVEL)
        self._handlers: List[py_l.Handler] = []

        self._log_file: Optional[Path] = None
        self._console_log_level: int = to_level(console_log_level)
        self._file_log_level: int = to_level(file_log_level)
        self._configure_logging(log_file=log_file)

    def _configure_logging(
        self,
        log_file: Any = UNSET,
        console_log_level: Optional[str] = None,
        file_log_level: Optional[str] = None,
    ) -> None:
        """Arguments left unset keep their current value. Nothing changes if one is invalid."""
        console_level = (
            to_level(console_log_level)
            if console_log_level is not None
            else self._console_log_level
        )
        file_level = (
            to_level(file_log_level)
            if file_log_level is not None
            else self._file_log_level
        )

        self._console_log_level = console_level
        self._file_log_level = file_level
        if log_file is not UNSET:
            # absolute, so that a later change of directory does not move the log file
            self._log_file = Path(log_file).absolute() if log_file else None
        self._setup_handlers()

    @property
    def log_file(self) -> Optional[str]:
        return str(self._log_file) if self._log_file else None

    @property
    def console_log_level(self) -> str:
        return level_name(self._console_log_level)

    @property
    def file_log_level(self) -> str:
        return level_name(self._file_log_level)

    def _setup_handlers(self) -> None:
        for handler in self._handlers:
            self._logger.removeHandler(handler)
            handler.close()
        self._handlers = []

        console = py_l.StreamHandler()
        console.setLevel(self._console_log_level)
        console.setFormatter(Formatter(colorize=is_terminal(console.stream)))
        self._logger.addHandler(console)
        self._handlers.append(console)

        if self._log_file:
            self._handlers.append(
                self._add_file_handler(self._log_file, self._file_log_level)
            )

    def _add_file_handler(self, path: Path, level: int) -> py_l.FileHandler:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = py_l.FileHandler(str(path), encoding=FILE_ENCODING)
        handler.setLevel(level)
        handler.setFormatter(Formatter(to_file=True))
        self._logger.addHandler(handler)
        return handler

    @contextmanager
    def log_to(
        self, log_file: str, level: str = "DEBUG"
    ) -> Generator[None, None, None]:
        """In a ``with`` block, also log this thread's messages to ``log_file``."""
        handler = self._add_file_handler(Path(log_file).absolute(), to_level(level))
        # other threads' records (other tests) do not belong in this file
        handler.addFilter(ThreadFilter(threading.get_ident()))
        try:
            yield
        finally:
            self._logger.removeHandler(handler)
            handler.close()

    def _log(self, level: int, message: str, exc_info: bool) -> None:
        if not self._logger.isEnabledFor(level):
            return

        if exc_info:
            # Part of the message so that the traceback stays with its entry.
            message = f"{message}\n{traceback.format_exc().rstrip()}"

        # Report the caller's file and line, not this module's.
        # (logging's stacklevel argument needs Python 3.8.)
        frame: Any = sys._getframe(1)
        while frame.f_code.co_filename == __file__ and frame.f_back is not None:
            frame = frame.f_back
        record = self._logger.makeRecord(
            LOGGER_NAME,
            level,
            frame.f_code.co_filename,
            frame.f_lineno,
            message,
            (),
            None,
            func=frame.f_code.co_name,
            extra={"module_name": frame.f_globals.get("__name__", "")},
        )
        self._logger.handle(record)

    def log_debug(self, message: str, *, exc_info: bool = False) -> None:
        self._log(py_l.DEBUG, message, exc_info)

    def log_info(self, message: str, *, exc_info: bool = False) -> None:
        self._log(py_l.INFO, message, exc_info)

    def log_warning(self, message: str, *, exc_info: bool = False) -> None:
        self._log(py_l.WARNING, message, exc_info)

    def log_error(self, message: str, *, exc_info: bool = False) -> None:
        self._log(py_l.ERROR, message, exc_info)

    def log_critical(self, message: str, *, exc_info: bool = False) -> None:
        self._log(py_l.CRITICAL, message, exc_info)
