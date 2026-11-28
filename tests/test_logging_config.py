"""Tests for logging configuration."""

import logging

import pytest

from data_processor.exceptions import LogSetupError
from data_processor.logging_config import console_level, setup_logging


@pytest.mark.parametrize(
    "verbosity, expected",
    [(0, logging.WARNING), (1, logging.INFO), (2, logging.DEBUG), (5, logging.DEBUG)],
)
def test_console_level(verbosity, expected):
    assert console_level(verbosity) == expected


def test_log_file_records_debug_messages(tmp_path):
    log_file = tmp_path / "logs" / "run.log"  # the folder is created automatically
    setup_logging(verbosity=0, log_file=str(log_file))

    logging.getLogger("data_processor.example").debug("hello from the test")

    text = log_file.read_text(encoding="utf-8")
    assert "hello from the test" in text
    assert "DEBUG" in text


def test_calling_setup_twice_does_not_duplicate_handlers():
    setup_logging()
    logger = setup_logging()
    assert len(logger.handlers) == 1


def test_unwritable_log_file(tmp_path):
    blocker = tmp_path / "file.txt"
    blocker.write_text("x", encoding="utf-8")

    with pytest.raises(LogSetupError, match="Cannot open log file"):
        setup_logging(log_file=str(blocker / "run.log"))