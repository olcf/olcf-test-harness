"""Log one event of a run to the database, from inside a batch job.

    python -m oth.job.event --run-id ID --name EXECUTE --state STARTED \
        --path-to-run DIR
    python -m oth.job.event --run-id ID --name EXECUTE --exit-code 3 \
        --path-to-run DIR
"""

import argparse as ap
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

from oth.config import init_config
from oth.db import Event, EventName, EventState, get_db_hub
from oth.job import run_id
from oth.libraries import event_files
from oth.libraries.layout_of_apps_directory import AppTestLayout
from oth.output_hub import oh


def exit_code_event(text: str) -> Tuple[EventState, dict]:
    """The state and details of an event that ends with this exit code.

    An exit code of 0 is successful and any other is a failure. A code that is not
    a number is a failure that records no code."""
    code: Optional[int] = int(text) if re.fullmatch("[0-9]+", text) else None
    state = EventState.SUCCESSFUL if code == 0 else EventState.FAILED
    return state, {"exit_code": code}


def main(argv: Optional[List[str]] = None) -> int:
    parser = ap.ArgumentParser(description="Log an event of a run to the database.")
    parser.add_argument(
        "--run-id", type=run_id, required=True, help="the id of the run (a UUID)"
    )
    parser.add_argument(
        "--name", required=True, choices=[n.value for n in EventName], help="event name"
    )
    ends = parser.add_mutually_exclusive_group(required=True)
    ends.add_argument(
        "--state", choices=[s.value for s in EventState], help="event state"
    )
    ends.add_argument(
        "--exit-code",
        help="the exit code that ends the event, which is successful if it is 0 "
        "and failed otherwise",
    )
    parser.add_argument(
        "--path-to-run",
        type=Path,
        required=True,
        help="the run archive of the run, where the event file is written",
    )
    args = parser.parse_args(argv)
    if args.exit_code is None:
        state, details = EventState(args.state), None
    else:
        state, details = exit_code_event(args.exit_code)

    cfg = init_config()
    oh.configure_from_config(cfg)

    path_to_run = args.path_to_run

    # Share the log file of the run
    oh.configure(
        log_file=str(
            Path(
                path_to_run,
                AppTestLayout.test_logfile_dirname,
                AppTestLayout.app_logger_filename,
            )
        )
    )

    try:
        event = Event(
            args.run_id,
            EventName(args.name),
            state,
            details=details,
        )
        app, test = path_to_run.parts[-4:-2]
        get_db_hub().log_event(event, application=app, test=test)
        event_files.write_event_file(event, path_to_run)
    except (TypeError, ValueError) as e:
        oh.log_error(f"The event is not logged to the database: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
