import argparse as ap
import re
import shutil
import signal
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import List, Sequence

from oth.db import Event, Run, get_db_hub, job_id, run_status, run_walltime
from oth.libraries.output_hub import oh
from oth.libraries.output_hub.terminal import is_terminal

from .display import color_status, format_duration, format_table, wrap_line

_UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
_DURATION = re.compile(r"^(\d+)([smhdw])$")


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

    # --limit is applied after the status filter, so it is not passed to the database
    runs: List[Run] = db.get_runs(
        start=now - args.start,
        end=now - args.end,
        application=args.application,
        test=args.test,
    )

    rows: List[Sequence[str]] = []
    for run in runs:
        events: List[Event] = db.get_events(run.run_id)
        completion = db.get_completion(run.run_id)
        label, finished = run_status(events, completion)
        if args.not_complete and finished:
            continue
        if args.not_ok and label == "SUCCESSFUL":
            continue
        took = run_walltime(events, now, completed=finished)
        took_text = "-" if took is None else format_duration(took)
        rows.append(
            (
                str(run.run_id),
                run.application,
                run.test,
                label,
                took_text,
                run.scheduler or "-",
                job_id(events) or "-",
            )
        )

    if not rows:
        return "No runs found."

    shown = rows[: args.limit]
    if is_terminal(sys.stdout):
        shown = [(*row[:3], color_status(row[3]), *row[4:]) for row in shown]
    parts: List[str] = [
        format_table(
            (
                "RUN ID",
                "APPLICATION",
                "TEST",
                "STATUS",
                "RUN TIME",
                "SCHEDULER",
                "JOB",
            ),
            shown,
        )
    ]
    if len(shown) < len(rows):
        parts.append(
            f"\nShowing {len(shown)} of {len(rows)} runs, use --limit to see more."
        )

    return "\n".join(parts)
