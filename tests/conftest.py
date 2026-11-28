"""Shared fixtures for the test suite."""

import logging
from pathlib import Path

import pytest

from data_processor.cleaner import CleaningConfig, clean_dataset
from data_processor.reader import read_dataset

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"


@pytest.fixture(autouse=True)
def reset_package_logger():
    """Remove log handlers added by a test so tests do not affect each other."""
    yield
    logger = logging.getLogger("data_processor")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    logger.setLevel(logging.NOTSET)
    logger.propagate = True


@pytest.fixture
def users_csv():
    return SAMPLE_DIR / "messy_users.csv"


@pytest.fixture
def users_json():
    return SAMPLE_DIR / "messy_users.json"


@pytest.fixture
def sales_csv():
    return SAMPLE_DIR / "sales.csv"


@pytest.fixture
def rules_file():
    return SAMPLE_DIR / "rules_users.json"


@pytest.fixture
def users_clean(users_csv):
    """Cleaned users data; invalid values stay missing (no filling)."""
    df, _ = clean_dataset(read_dataset(users_csv), CleaningConfig(numeric_fill="none"))
    return df


@pytest.fixture
def sales_clean(sales_csv):
    """Cleaned sales data; nothing is filled."""
    df, _ = clean_dataset(read_dataset(sales_csv), CleaningConfig(numeric_fill="none"))
    return df