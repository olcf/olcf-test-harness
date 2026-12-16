import argparse as ap
from uuid import UUID


def run_id(text: str) -> str:
    """An argparse type for a run id, which is a UUID. Returns it normalized."""
    try:
        return str(UUID(text))
    except ValueError:
        raise ap.ArgumentTypeError(f"{text!r} is not a UUID") from None
