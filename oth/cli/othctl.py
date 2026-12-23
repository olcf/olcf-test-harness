import argparse as ap
import sys
from typing import List

from oth import __version__
from oth.config import DB_ONLY, RUN, TESTS, ConfigError, init_config
from oth.libraries.output_hub import oh

from .avail import avail
from .checkout import checkout
from .create import create
from .info import info
from .run import run
from .status import DEFAULT_STATUS_FORMAT, duration, interval, status
from .update import update

# The settings each subcommand needs besides the database
REQUIRED_SETTINGS = {
    "avail": TESTS,
    "checkout": TESTS,
    "create": TESTS,
    "run": RUN,
    "status": DB_ONLY,
    "info": DB_ONLY,
    "update": DB_ONLY,
}


def comma_separated_items(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def add_run_selection_arguments(parser: ap.ArgumentParser) -> None:
    """The arguments that select which runs a command looks at."""
    parser.add_argument(
        "--start",
        default="1d",
        type=duration,
        help="how far back the search window starts, for example 90m, 12h or 7d",
    )
    parser.add_argument(
        "--end",
        default="0s",
        type=duration,
        help="how far back the search window ends, for example 90m, 12h or 7d",
    )
    parser.add_argument(
        "--application", type=str, default=None, help="show only this application"
    )
    parser.add_argument("--test", type=str, default=None, help="show only this test")


def max_resubmit(value: str) -> int:
    """An argparse type for a count of resubmissions, where -1 means no limit."""
    try:
        count = int(value)
    except ValueError:
        count = -2
    if count < -1:
        raise ap.ArgumentTypeError(
            f"invalid count {value!r}, expected 0, a positive number, or -1"
        )
    return count


def main() -> None:
    # argument parser
    arg_parser: ap.ArgumentParser = ap.ArgumentParser(
        prog="othctl",
        description="OLCF Test Harness CLI driver.",
        epilog="See https://github.com/olcf/olcf-test-harness.git",
        formatter_class=ap.ArgumentDefaultsHelpFormatter,
    )
    arg_parser.add_argument(
        "--version",
        action="version",
        version=f"OLCF Test Harness: {__version__}",
    )
    arg_parser.add_argument(
        "-l",
        "--log-level",
        default=ap.SUPPRESS,  # keeps argparse from appending "(default: None)" to the help
        type=str,
        choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
        required=False,
        help="logging level for the console and log file (default: WARNING)",
    )
    arg_parser.add_argument(
        "-c",
        "--config-file",
        type=str,
        required=False,
        help="machine configuration file",
    )

    # No public type for arg_parser.add_subparsers
    sub_parsers = arg_parser.add_subparsers(
        dest="subcommand", help="harness action"
    )  # TODO: add required=True when Python >= 3.7

    # create subparser
    create_parser: ap.ArgumentParser = sub_parsers.add_parser(
        "create",
        help="create application test",
        formatter_class=ap.ArgumentDefaultsHelpFormatter,
    )
    create_parser.add_argument(
        "application",
        type=str,
        help="application to be tested",
    )
    create_parser.add_argument(
        "test",
        type=str,
        help="name of the application test",
    )
    create_parser.add_argument(
        "--scheduler",
        default="slurm",
        type=str,
        choices=("slurm",),
        required=False,
        help="test scheduler",
    )

    # avail subparser
    sub_parsers.add_parser(
        "avail",
        help="print the available tests",
        formatter_class=ap.ArgumentDefaultsHelpFormatter,
    )

    # checkout subparser
    checkout_parser: ap.ArgumentParser = sub_parsers.add_parser(
        "checkout",
        help="clone application repositories from an input file",
        formatter_class=ap.ArgumentDefaultsHelpFormatter,
    )
    checkout_parser.add_argument(
        "-i",
        "--input-file",
        default="oth.input",
        type=str,
        required=False,
        help="input file",
    )
    checkout_parser.add_argument(
        "--app-filter",
        default=[],
        type=comma_separated_items,
        required=False,
        help="comma-separated list of regular expressions or strings used to select specific applications from the provided input file",
    )

    # info subparser
    info_parser: ap.ArgumentParser = sub_parsers.add_parser(
        "info",
        help="show info about a run",
        formatter_class=ap.ArgumentDefaultsHelpFormatter,
    )
    info_parser.add_argument("run_id", type=str, help="run id (a UUID)")
    info_parser.add_argument(
        "-l", "--long", action="store_true", help="print all info, events, and metrics"
    )
    info_parser.add_argument(
        "-j", "--json", action="store_true", help="print the full report as JSON"
    )

    # run subparser
    run_parser: ap.ArgumentParser = sub_parsers.add_parser(
        "run",
        help="launch application tests",
        formatter_class=ap.ArgumentDefaultsHelpFormatter,
    )
    run_parser.add_argument(
        "application",
        nargs="?",
        default=None,
        help="application of a single test to run",
    )
    run_parser.add_argument(
        "test",
        nargs="?",
        default=None,
        help="name of the single test to run",
    )
    run_parser.add_argument(
        "-i",
        "--input-file",
        default=ap.SUPPRESS,  # so an explicit -i can be told apart from the default
        type=str,
        required=False,
        help="input file (default: oth.input)",
    )
    run_parser.add_argument(
        "--shuffle", action="store_true", help="shuffle the test launch order"
    )
    run_parser.add_argument(
        "-o",
        "--output",
        default="screen",
        type=str,
        choices=("screen", "logfile"),
        required=False,
        help="test output method",
    )
    run_parser.add_argument(
        "--max-resubmit",
        default=0,
        type=max_resubmit,
        help="how many times a test may resubmit itself; 0 for none, -1 for no limit",
    )
    run_parser.add_argument(
        "-sb",
        "--separate-build-stdio",
        action="store_true",
        required=False,
        help="separate build output into build_out.stderr.txt and build_out.stdout.txt",
    )
    run_parser.add_argument(
        "--reuse-first-build",
        action="store_true",
        required=False,
        help="for re-submittable tests, re-use the first build in the chain",
    )
    run_parser.add_argument(
        "--reuse-build-from-id",
        action="store",
        default=None,
        type=str,
        required=False,
        help="re-use build from specified test ID",
    )
    run_parser.add_argument(
        "--app-filter",
        default=[],
        type=comma_separated_items,
        required=False,
        help="comma-separated list of regular expressions or strings used to select specific applications from the provided input file",
    )
    run_parser.add_argument(
        "--test-filter",
        default=[],
        type=comma_separated_items,
        required=False,
        help="comma-separated list of regular expressions or strings used to select specific tests from the provided input file",
    )

    # status subparser
    status_parser: ap.ArgumentParser = sub_parsers.add_parser(
        "status",
        help="show the status of runs",
        formatter_class=ap.ArgumentDefaultsHelpFormatter,
    )
    status_parser.add_argument(
        "-f",
        "--format",
        default=ap.SUPPRESS,
        help=f"format string (Python style) for output fields; (application, job_id, run_id, run_tag, run_time, scheduler, status, test) (default: '{DEFAULT_STATUS_FORMAT}')",
    )
    add_run_selection_arguments(status_parser)
    status_parser.add_argument(
        "--not-complete",
        action="store_true",
        help="show only unfinished runs",
    )
    status_parser.add_argument(
        "--not-ok",
        action="store_true",
        help="show only unfinished or failed runs",
    )
    status_parser.add_argument(
        "-n",
        "--limit",
        default=50,
        type=int,
        help="show at most this many runs, newest first",
    )
    status_parser.add_argument(
        "-w",
        "--watch",
        nargs="?",
        const=5.0,
        default=None,
        type=interval,
        metavar="SECONDS",
        help="refresh the table until interrupted, every SECONDS (5 if not given)",
    )

    # update subparser
    update_parser: ap.ArgumentParser = sub_parsers.add_parser(
        "update",
        help="update unfinished runs",
        formatter_class=ap.ArgumentDefaultsHelpFormatter,
    )
    add_run_selection_arguments(update_parser)

    # parse args
    args, unknown = arg_parser.parse_known_args()
    if unknown:
        sub_parser = sub_parsers.choices.get(args.subcommand, arg_parser)
        sub_parser.error("unrecognized arguments: {}".format(" ".join(unknown)))
    # additional args validation
    if args.subcommand == "run":
        if bool(args.application) != bool(args.test):
            sub_parsers.choices["run"].error(
                "give both an application and a test, or neither"
            )
        if args.application and (
            hasattr(args, "input_file") or args.app_filter or args.test_filter
        ):
            sub_parsers.choices["run"].error(
                "an application and test cannot be combined with "
                "--input-file, --app-filter or --test-filter"
            )
    if args.subcommand in ("status", "update") and args.start < args.end:
        (status_parser if args.subcommand == "status" else update_parser).error(
            "--start must be at least as far in the past as --end"
        )

    # Load the runtime configuration now that the config file is known. The
    # CLI log level overrides OTHCTL_LOG_LEVEL when given.
    cli_level = getattr(args, "log_level", None)
    try:
        cfg = init_config(
            config_file=args.config_file,
            overrides={
                "OTHCTL_LOG_LEVEL": cli_level,
                "OTHCTL_CONSOLE_LOG_LEVEL": cli_level,
                "OTHCTL_FILE_LOG_LEVEL": cli_level,
            },
            required=REQUIRED_SETTINGS.get(args.subcommand, DB_ONLY),
        )
    except ConfigError as e:
        arg_parser.exit(2, f"othctl {args.subcommand}: {e}\n")

    # start harness; oh takes its settings from the config
    oh.configure_from_config(cfg)
    oh.configure(log_file=cfg.log_file or "main.log")
    oh.log_info("starting harness")
    oh.log_info(f"invoked with: '{' '.join(sys.argv[1:])}'")

    oh.log_debug(f"parsed command line options: {args}")
    oh.log_info(f"Using machine config: {args.config_file}")

    # branch to sub-command
    if args.subcommand == "avail":
        avail(args)
    elif args.subcommand == "checkout":
        checkout(args)
    elif args.subcommand == "create":
        create(args)
    elif args.subcommand == "info":
        info(args)
    elif args.subcommand == "run":
        run(args)
    elif args.subcommand == "status":
        status(args)
    elif args.subcommand == "update":
        update(args)
    else:
        # TODO: remove when >= Python 3.7 because we can add required=True to add_subparsers
        raise ValueError(
            "you must specify a valid subcommand - options: (avail, checkout, create, info, run, status, update)"
        )

    oh.log_info("ending harness")


if __name__ == "__main__":
    main()
