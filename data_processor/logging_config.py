"""Configure logging for the data processor."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from data_processor.exceptions import LogSetupError

# Every module logs under this name via logging.getLogger(__name__)
PACKAGE_LOGGER_NAME = "data_processor"

CONSOLE_FORMAT = "%(levelname)s: %(message)s"
FILE_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"


def console_level(verbosity: int) -> int:
    """Map the number of -v flags to a console log level."""
    if verbosity >= 2:
        return logging.DEBUG
    if verbosity == 1:
        return logging.INFO
    return logging.WARNING


def setup_logging(verbosity: int = 0, log_file: str | None = None) -> logging.Logger:
    """Attach a console handler and, optionally, a file handler.

    The console shows messages at the level chosen by `verbosity`.
    The log file always records everything down to DEBUG.

    Raises:
        LogSetupError: If the log file cannot be opened.
    """
    logger = logging.getLogger(PACKAGE_LOGGER_NAME)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    # Remove handlers from a previous call so messages are not duplicated
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    console = logging.StreamHandler(sys.stderr)
    console.setLevel(console_level(verbosity))
    console.setFormatter(logging.Formatter(CONSOLE_FORMAT))
    logger.addHandler(console)

    if log_file:
        path = Path(log_file)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(path, encoding="utf-8")
        except OSError as exc:
            raise LogSetupError(f"Cannot open log file {path}: {exc}") from exc

        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter(FILE_FORMAT))
        logger.addHandler(file_handler)

    return logger