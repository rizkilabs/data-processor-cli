"""Read CSV and JSON datasets into Pandas DataFrames."""

import logging
from pathlib import Path

import pandas as pd

from data_processor.exceptions import DataLoadError

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".csv", ".json"}


def read_dataset(path):
    """Read a CSV or JSON file and return it as a DataFrame.

    Args:
        path: Path to a .csv or .json file.

    Returns:
        A DataFrame with the raw (uncleaned) data.

    Raises:
        DataLoadError: If the file is missing, unsupported, unreadable,
            empty, or malformed.
    """
    file_path = Path(path)

    if not file_path.is_file():
        raise DataLoadError(f"File not found: {file_path}")

    extension = file_path.suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise DataLoadError(
            f"Unsupported file format '{extension}'. Supported formats: {supported}"
        )

    logger.info("Reading %s", file_path)

    try:
        if extension == ".csv":
            df = pd.read_csv(file_path)
        else:
            # Keep date-like columns as plain values; the cleaner handles them later
            df = pd.read_json(file_path, convert_dates=False)
    except UnicodeDecodeError as exc:
        # Must come before ValueError because UnicodeDecodeError is a subclass of it
        raise DataLoadError(f"Cannot decode {file_path} as UTF-8 text: {exc}") from exc
    except pd.errors.EmptyDataError as exc:
        raise DataLoadError(f"File is empty: {file_path}") from exc
    except (pd.errors.ParserError, ValueError) as exc:
        raise DataLoadError(f"Malformed content in {file_path}: {exc}") from exc
    except OSError as exc:
        # For example a permission problem
        raise DataLoadError(f"Cannot read {file_path}: {exc}") from exc

    if df.empty:
        raise DataLoadError(f"No data rows found in {file_path}")

    logger.info(
        "Loaded %d rows and %d columns from %s", len(df), len(df.columns), file_path
    )
    logger.debug("Columns: %s", list(df.columns))
    return df