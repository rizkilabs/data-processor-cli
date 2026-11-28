"""Read CSV and JSON datasets into Pandas DataFrames."""

from pathlib import Path

import pandas as pd

from data_processor.exceptions import DataLoadError

SUPPORTED_EXTENSIONS = {".csv", ".json"}


def read_dataset(path):
    """Read a CSV or JSON file and return it as a DataFrame.

    Args:
        path: Path to a .csv or .json file.

    Returns:
        A DataFrame with the raw (uncleaned) data.

    Raises:
        DataLoadError: If the file is missing, unsupported, empty, or malformed.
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

    try:
        if extension == ".csv":
            df = pd.read_csv(file_path)
        else:
            # Keep date-like columns as plain values; the cleaner handles them later
            df = pd.read_json(file_path, convert_dates=False)
    except pd.errors.EmptyDataError as exc:
        raise DataLoadError(f"File is empty: {file_path}") from exc
    except (pd.errors.ParserError, ValueError) as exc:
        raise DataLoadError(f"Malformed content in {file_path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise DataLoadError(f"Cannot decode {file_path} as text: {exc}") from exc

    if df.empty:
        raise DataLoadError(f"No data rows found in {file_path}")

    return df