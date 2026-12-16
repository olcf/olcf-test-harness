"""A file for every event of a run, in the run archive of the run.

    <run archive>/events/<name>_<state>.json    {"run": {...}, "event": {...}}

Each file holds the run and the event together, so the run archive keeps its own record
of what happened to the run, whatever the databases have. Nothing here uses a database
to find the run: the process is told its run archive, knows the run when it created it,
and otherwise reads the run back from an event file that is already there.
"""

import json
import os
from pathlib import Path
from typing import Dict, Optional, Union

from oth.db import Event, Run
from oth.libraries.output_hub import oh

EVENTS_DIRNAME = "events"

# The runs created by this process, by run id
_runs: Dict[str, dict] = {}


def remember_run(run: Run) -> None:
    """Keep the run, to put it in the files of its events."""
    _runs[str(run.run_id)] = run.as_dict()


def _run_from_event_files(events: Path) -> Optional[dict]:
    """The run of an event file that is already there, from this or another process."""
    for path in sorted(events.glob("*_*.json")):
        try:
            run = json.loads(path.read_text(encoding="utf-8")).get("run")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(run, dict):
            return run
    return None


def write_event_file(event: Event, path_to_run: Union[Path, str]) -> None:
    """Write the file of an event. An event that has a file already keeps it.

    A failure is logged and does not affect the run."""
    try:
        events = Path(path_to_run, EVENTS_DIRNAME)
        events.mkdir(parents=True, exist_ok=True)
        path = events / f"{event.name.value}_{event.state.value}.json"
        if path.exists():
            return

        run = _runs.get(str(event.run_id)) or _run_from_event_files(events)
        content = {"run": run, "event": event.as_dict()}

        # Written under another name and renamed, so that a reader never sees half a file
        temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        temporary.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)
    except OSError as e:
        oh.log_error(f"The event file is not written: {e}", exc_info=True)
