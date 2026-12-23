import argparse as ap
import re
import shutil
import signal
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List

from oth.config import get_config
from oth.db import Event, Run, get_db_hub, job_id, run_status, run_time
from oth.libraries.output_hub import oh
from oth.libraries.output_hub.terminal import is_terminal

from .display import color_status, format_duration, wrap_line

_UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
_DURATION = re.compile(r"^(\d+)([smhdw])$")

DEFAULT_STATUS_FORMAT: str = "{run_id:<36.36} {application:<12.12} {test:<20.20} {status:<14.14} {run_tag:<10.10} {job_id:<8.8}"


def duration(value: str) -> timedelta:
    """An argparse type for a span of time such as 90m, 12h or 7d."""
    match = _DURATION.match(value.strip())
    if match is None:
        raise ap.ArgumentTypeError(
            f"invalid duration {value!r}, expected a number and one of "
            f"s, m, h, d or w, for example 12h"
        )
    return timedelta(seconds=int(match.group(1)) * _UNIT_SECONDS[match.group(2)])


def interval(value: str) -> float:
    """An argparse type for a number of seconds greater than zero."""
    try:
        seconds = float(value)
    except ValueError:
        seconds = 0.0
    if seconds <= 0:
        raise ap.ArgumentTypeError(
            f"invalid interval {value!r}, expected a number of seconds above 0"
        )
    return seconds


class _ColoredStatus(str):
    def __format__(self, spec: str) -> str:
        colored = color_status(str(self))
        text = super().__format__(spec)
        return colored.replace(str(self), text, 1)


# Terminal control codes: the alternate screen leaves the user's scrollback alone,
# and a frame is drawn over the last one from the top left corner
_ENTER_SCREEN = "\033[?1049h\033[?25l"
_LEAVE_SCREEN = "\033[?25h\033[?1049l"
_HOME = "\033[H"
_ERASE_LINE_END = "\033[K"
_ERASE_BELOW = "\033[J"


def status(args: ap.Namespace) -> None:
    db = get_db_hub()
    if args.watch is None:
        oh.print(_render(db, args))
        return

    tty = is_terminal(sys.stdout)
    resized = threading.Event()
    previous_handler = None
    if tty:
        sys.stdout.write(_ENTER_SCREEN)
        if hasattr(signal, "SIGWINCH"):
            previous_handler = signal.signal(
                signal.SIGWINCH, lambda signum, frame: resized.set()
            )
    try:
        next_refresh = 0.0
        table = header = ""
        while True:
            if time.monotonic() >= next_refresh:
                next_refresh = time.monotonic() + args.watch
                updated = datetime.now(timezone.utc).astimezone().strftime("%H:%M:%S")
                header = f"Every {args.watch:g}s, updated {updated}, Ctrl-C to quit"
                table = _render(db, args)
            _draw(f"{header}\n\n{table}", tty)
            # A resize redraws the same table at once, without asking the database
            resized.wait(max(0.0, next_refresh - time.monotonic()))
            resized.clear()
    except KeyboardInterrupt:
        pass
    finally:
        if previous_handler is not None:
            signal.signal(signal.SIGWINCH, previous_handler)
        if tty:
            sys.stdout.write(_LEAVE_SCREEN)
            sys.stdout.flush()


def _draw(frame: str, tty: bool) -> None:
    """Show a frame of the watch: over the last one on a terminal, else after it."""
    if not tty:
        sys.stdout.write(frame + "\n\n")
        sys.stdout.flush()
        return

    size = shutil.get_terminal_size()
    # Long lines wrap, and what does not fit on the screen is cut off at the
    # bottom, so the header always stays at the top
    lines = [
        piece for line in frame.split("\n") for piece in wrap_line(line, size.columns)
    ]
    sys.stdout.write(
        _HOME
        + "".join(line + _ERASE_LINE_END + "\n" for line in lines[: size.lines - 1])
        + _ERASE_BELOW
    )
    sys.stdout.flush()


def _render(db, args: ap.Namespace) -> str:
    now = datetime.now(timezone.utc)

    runs: List[Run] = db.get_runs(
        start=now - args.start,
        end=now - args.end,
        application=args.application,
        test=args.test,
    )

    rows: List[Dict[str, str]] = []
    colorize = is_terminal(sys.stdout)
    for run in runs:
        events: List[Event] = db.get_events(run.run_id)
        completion = db.get_completion(run.run_id)
        label, finished = run_status(events, completion)
        if args.not_complete and finished:
            continue
        if args.not_ok and label == "SUCCESSFUL":
            continue
        _run_time = run_time(events, now, completed=finished)
        rows.append(
            {
                "application": run.application,
                "job_id": job_id(events) or "-",
                "run_id": str(run.run_id),
                "run_tag": run.run_tag or "-",
                "run_time": "-" if _run_time is None else format_duration(_run_time),
                "scheduler": run.scheduler or "-",
                "status": _ColoredStatus(label) if colorize else label,
                "test": run.test,
            }
        )

    if not rows:
        return "No runs found."

    shown = rows[: args.limit]
    format_str: str = DEFAULT_STATUS_FORMAT
    if "format" in args:
        format_str = args.format
    elif get_config().status_format is not None:
        format_str = str(get_config().status_format)
    try:
        parts: List[str] = [
            format_str.format(
                application="APPLICATION",
                job_id="JOB ID",
                run_id="RUN ID",
                run_tag="RUN TAG",
                run_time="RUN TIME",
                scheduler="SCHEDULER",
                status="STATUS",
                test="TEST",
            )
        ]
        for row in shown:
            parts.append(format_str.format(**row))
    except Exception:
        oh.log_critical(f"invalid status format: {format_str!r}", exc_info=True)
        sys.exit(1)
    if len(shown) < len(rows):
        parts.append(
            f"\nShowing {len(shown)} of {len(rows)} runs, use --limit to see more."
        )

    return "\n".join(parts)
