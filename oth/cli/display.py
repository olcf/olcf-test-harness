import re
from datetime import datetime, timedelta
from typing import List, Sequence

_ANSI = re.compile(r"\033\[[0-9;]*m")

_GREEN, _RED, _YELLOW, _RESET = "\033[1;32m", "\033[1;31m", "\033[1;33m", "\033[0m"


def _visible_len(text: str) -> int:
    """Length of ``text`` as displayed, ignoring ANSI color codes."""
    return len(_ANSI.sub("", text))


def _ljust(text: str, width: int) -> str:
    return text + " " * (width - _visible_len(text))


def wrap_line(text: str, width: int) -> List[str]:
    """Split ``text`` into pieces of at most ``width`` displayed characters, the way
    a terminal wraps it. A color that spans a split continues on the next piece."""
    pieces: List[str] = []
    current: List[str] = []
    color = ""  # the color code in effect, to carry over a split
    shown = 0
    i = 0
    while i < len(text):
        code = _ANSI.match(text, i)
        if code:
            current.append(code.group())
            color = "" if code.group() == _RESET else code.group()
            i = code.end()
            continue
        if shown >= width:
            pieces.append("".join(current) + (_RESET if color else ""))
            current, shown = [color], 0
        current.append(text[i])
        shown += 1
        i += 1
    pieces.append("".join(current))
    return pieces


def local_time(moment: datetime) -> str:
    """A UTC timestamp as local time, to the second."""
    return moment.astimezone().strftime("%Y-%m-%d %H:%M:%S")


def color_status(label: str) -> str:
    """A run status label in green when successful, red when failed, else yellow."""
    if label == "SUCCESSFUL":
        color = _GREEN
    elif label.endswith("_FAILED"):
        color = _RED
    else:
        color = _YELLOW
    return f"{color}{label}{_RESET}"


def format_duration(span: timedelta) -> str:
    """A span of time as e.g. 1d 2h 03m 04s, leaving out the leading zero units."""
    seconds: int = max(0, int(span.total_seconds()))
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    if days:
        return f"{days}d {hours}h {minutes:02d}m {seconds:02d}s"
    if hours:
        return f"{hours}h {minutes:02d}m {seconds:02d}s"
    if minutes:
        return f"{minutes}m {seconds:02d}s"
    return f"{seconds}s"


def format_table(headers: Sequence[str], rows: List[Sequence[str]]) -> str:
    widths: List[int] = [
        max(_visible_len(str(cell)) for cell in column)
        for column in zip(headers, *rows)
    ]

    def line(cells: Sequence[str]) -> str:
        return "  ".join(_ljust(str(c), w) for c, w in zip(cells, widths)).rstrip()

    return "\n".join([line(headers)] + [line(row) for row in rows])
