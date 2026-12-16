"""Terminal detection shared by logging and printing."""

from typing import Any


def is_terminal(stream: Any) -> bool:
    """Whether ``stream`` is an interactive terminal, where colors make sense."""
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):  # no isatty, or a closed stream
        return False
