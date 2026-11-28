"""Command-line interface for the data processor."""

from __future__ import annotations

import argparse
import loggin
import sys
from pathlib import Path

import pandas as pd

from data_processor import __version__

from data_processor.cleaner import (
    NUMERIC_FILL_STRATEGIES,
    CleaningConfig,
    CleaningReport,
    clean_dataset,
)
from data_processor.exceptions import (
    DataProcessorError,
    DataWriteError,
    TransformError,
)

from data_processor.logging_config import setup_logging
from data_processor.reader import read_dataset
from data_processor.rules_loader import load_rules
from data_processor.transformer import (
    aggregate,
    describe_numeric,
    filter_rows,
    sort_rows,
)
from data_processor.validator import split_by_validity, validate_dataset
from data_processor.writer import write_dataset

# Exit codes (argparse itself uses 2 for invalid usage)
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_VALIDATION_FAILED = 3
EXIT_INTERRUPTED = 130

# Maximum rows printed to the terminal when no --output file is given
PREVIEW_ROWS = 20

logger = logging.getLogger(__name__)

# Options that write a file, with the flag name shown in error messages
FILE_OPTIONS = {
    "output": "--output",
    "valid_output": "--valid-output",
    "invalid_output": "--invalid-output",
    "log_file": "--log-file",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def build_config(args: argparse.Namespace) -> CleaningConfig:
    """Translate command-line options into a cleaning configuration."""
    return CleaningConfig(
        required_columns=args.required,
        numeric_columns=args.numeric_columns,
        date_columns=args.date_columns,
        numeric_fill=args.fill,
        text_fill=args.text_fill,
    )


def format_report(report: CleaningReport) -> str:
    """Format the cleaning report as aligned text."""
    rows = [
        ("Rows before", report.rows_before),
        ("Rows after", report.rows_after),
        ("Empty rows removed", report.empty_rows_removed),
        ("Duplicates removed", report.duplicates_removed),
        ("Invalid numbers", report.invalid_numeric_values),
        ("Invalid dates", report.invalid_dates),
        ("Rows missing required values", report.rows_missing_required),
        ("Missing values filled", report.missing_values_filled),
    ]
    width = max(len(label) for label, _ in rows)
    lines = ["Cleaning report"]
    lines += [f"  {label:<{width}}  {value}" for label, value in rows]
    return "\n".join(lines)


def preview(df: pd.DataFrame, decimals: int | None = None) -> str:
    """Format the first rows of a DataFrame for terminal output."""
    if df.empty:
        return "(no rows)"

    shown = df.head(PREVIEW_ROWS)
    if decimals is not None:
        shown = shown.round(decimals)

    text = shown.to_string(index=False)
    hidden = len(df) - len(shown)
    if hidden > 0:
        text += f"\n... {hidden} more rows (use --output to save everything)"
    return text


def emit(df: pd.DataFrame, output: str | None, decimals: int | None = None) -> None:
    """Save the result to a file, or print a preview when no file is given."""
    if output:
        write_dataset(df, output)
        print(f"Saved {len(df)} rows to {output}")
    else:
        print(preview(df, decimals))


def check_output_paths(args: argparse.Namespace) -> None:
    """Refuse to overwrite an input file (data or rules) with a result or log file."""
    protected = {Path(args.input).resolve()}
    rules = getattr(args, "rules", None)
    if rules:
        protected.add(Path(rules).resolve())

    for name, flag in FILE_OPTIONS.items():
        target = getattr(args, name, None)
        if target and Path(target).resolve() in protected:
            raise DataWriteError(f"{flag} must not point to an input file ({target})")

def load_and_clean(args: argparse.Namespace) -> pd.DataFrame:
    """Read the input file, clean it, print the report, and return the data."""
    raw = read_dataset(args.input)
    cleaned, report = clean_dataset(raw, build_config(args))
    print(format_report(report))
    print()
    return cleaned


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------


def cmd_clean(args: argparse.Namespace) -> int:
    df = load_and_clean(args)
    emit(df, args.output)
    return EXIT_OK


def cmd_validate(args: argparse.Namespace) -> int:
    df = load_and_clean(args)

    rules = load_rules(args.rules)
    result = validate_dataset(df, rules)
    print(f"Validation: checked {result.total_rows} rows against {len(rules)} rules")

    if result.is_valid:
        print("All rows are valid")
    else:
        print(f"Found {len(result.issues)} issues in {len(result.invalid_rows)} rows")
        for key, count in sorted(result.summary().items()):
            print(f"  {key}: {count}")
        print()
        print("Row numbers are 0-based positions in the cleaned data")
        print(preview(result.to_dataframe()))

    if args.output:
        write_dataset(result.to_dataframe(), args.output)
        print(f"Saved issue report to {args.output}")

    if args.valid_output or args.invalid_output:
        valid, invalid = split_by_validity(df, result)
        if args.valid_output:
            write_dataset(valid, args.valid_output)
            print(f"Saved {len(valid)} valid rows to {args.valid_output}")
        if args.invalid_output:
            write_dataset(invalid, args.invalid_output)
            print(f"Saved {len(invalid)} invalid rows to {args.invalid_output}")

    return EXIT_OK if result.is_valid else EXIT_VALIDATION_FAILED


def cmd_stats(args: argparse.Namespace) -> int:
    df = load_and_clean(args)
    stats = describe_numeric(df, args.columns)
    table = stats.rename_axis("column").reset_index()
    emit(table, args.output, decimals=2)
    return EXIT_OK


def cmd_filter(args: argparse.Namespace) -> int:
    if not args.where and not args.sort:
        raise TransformError("Provide at least one --where condition or a --sort column")

    df = load_and_clean(args)

    result = df
    if args.where:
        result = filter_rows(result, args.where)
    if args.sort:
        result = sort_rows(result, args.sort, descending=args.desc)

    print(f"Matched {len(result)} of {len(df)} rows")
        print(f"Matched {len(result)} of {len(df)} rows")
    if result.empty:
        logger.warning("No rows matched the filter, so the result is empty")
    emit(result, args.output)
    emit(result, args.output)
    return EXIT_OK


def cmd_aggregate(args: argparse.Namespace) -> int:
    df = load_and_clean(args)
    result = aggregate(df, args.group_by, args.metrics)
    emit(result, args.output, decimals=2)
    return EXIT_OK


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------


def build_common_parser() -> argparse.ArgumentParser:
    """Create the options shared by every command (input, output, cleaning)."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("input", help="path to a .csv or .json file")
    common.add_argument(
        "-o", "--output", help="save the result to a .csv or .json file"
    )

    cleaning = common.add_argument_group("cleaning options")
    cleaning.add_argument(
        "--fill",
        choices=sorted(NUMERIC_FILL_STRATEGIES),
        default="none",
        help="how to fill missing numeric values (default: none, keep them missing)",
    )
    cleaning.add_argument(
        "--text-fill",
        metavar="TEXT",
        help="replacement for missing text values (default: keep them missing)",
    )
    cleaning.add_argument(
        "--required",
        nargs="+",
        default=[],
        metavar="COLUMN",
        help="drop rows that have no value in these columns",
    )
    cleaning.add_argument(
        "--numeric-columns",
        nargs="+",
        metavar="COLUMN",
        help="columns to treat as numbers (default: auto-detect)",
    )
    cleaning.add_argument(
        "--date-columns",
        nargs="+",
        metavar="COLUMN",
        help="columns to treat as dates (default: columns with 'date' in the name)",
    )

        logging_group = common.add_argument_group("logging options")
    logging_group.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help="show more log messages on stderr (-v for info, -vv for debug)",
    )
    logging_group.add_argument(
        "--log-file",
        metavar="PATH",
        help="write a detailed debug log to this file",
    )
    return common


def build_parser() -> argparse.ArgumentParser:
    """Create the main parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="data_processor",
        description="Read, clean, validate, and process CSV/JSON datasets.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="command")
    common = build_common_parser()

    clean = subparsers.add_parser(
        "clean", parents=[common], help="clean a dataset and save or preview it"
    )
    clean.set_defaults(handler=cmd_clean)

    validate = subparsers.add_parser(
        "validate",
        parents=[common],
        help="clean a dataset and validate it against a rules file",
        description="Validate a dataset. With -o, the issue report is saved.",
    )
    validate.add_argument("--rules", required=True, help="path to a JSON rules file")
    validate.add_argument("--valid-output", help="save the rows that passed validation")
    validate.add_argument(
        "--invalid-output", help="save the rows that failed validation"
    )
    validate.set_defaults(handler=cmd_validate)

    stats = subparsers.add_parser(
        "stats", parents=[common], help="show statistics for numeric columns"
    )
    stats.add_argument(
        "--columns",
        nargs="+",
        metavar="COLUMN",
        help="numeric columns to describe (default: all numeric columns)",
    )
    stats.set_defaults(handler=cmd_stats)

    filter_parser = subparsers.add_parser(
        "filter", parents=[common], help="filter and sort rows"
    )
    filter_parser.add_argument(
        "--where",
        action="append",
        metavar="CONDITION",
        help='condition such as "age>=30" (repeat to combine; quote it in the shell)',
    )
    filter_parser.add_argument("--sort", metavar="COLUMN", help="sort by this column")
    filter_parser.add_argument(
        "--desc", action="store_true", help="sort in descending order"
    )
    filter_parser.set_defaults(handler=cmd_filter)

    aggregate_parser = subparsers.add_parser(
        "aggregate", parents=[common], help="group rows and compute metrics"
    )
    aggregate_parser.add_argument(
        "--group-by", nargs="+", required=True, metavar="COLUMN"
    )
    aggregate_parser.add_argument(
        "--metrics",
        nargs="+",
        required=True,
        metavar="COLUMN:FUNC",
        help="for example quantity:sum unit_price:mean",
    )
    aggregate_parser.set_defaults(handler=cmd_aggregate)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return an exit code."""
    args = build_parser().parse_args(argv)

    # Set up logging first. Errors here cannot be logged, so print them directly.
    try:
        check_output_paths(args)
        setup_logging(args.verbose, args.log_file)
    except DataProcessorError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_ERROR

    settings = {key: value for key, value in vars(args).items() if key != "handler"}
    logger.debug("Running command '%s' with settings: %s", args.command, settings)

    try:
        return args.handler(args)
    except DataProcessorError as exc:
        logger.error("%s", exc)
        return EXIT_ERROR
    except KeyboardInterrupt:
        logger.warning("Interrupted by user")
        return EXIT_INTERRUPTED
    except Exception as exc:  # last resort: a bug we did not anticipate
        logger.error(
            "Unexpected error (%s): %s. "
            "Re-run with -vv or --log-file PATH for the full traceback",
            type(exc).__name__,
            exc,
        )
        logger.debug("Traceback:", exc_info=True)
        return EXIT_ERROR