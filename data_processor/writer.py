"""Write DataFrames to CSV or JSON files."""

from pathlib import Path

import logging
import pandas as pd

from data_processor.exceptions import DataWriteError
logger = logging.getLogger(__name__)

SUPPORTED_OUTPUT_EXTENSIONS = {".csv", ".json"}


def _format_dates(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy where datetime columns are plain YYYY-MM-DD text.

    The cleaner only produces dates (no times), so this keeps the files tidy.
    Missing dates stay missing.
    """
    result = df.copy()
    for column in result.select_dtypes(include=["datetime"]).columns:
        result[column] = result[column].dt.strftime("%Y-%m-%d")
    return result


def write_dataset(df: pd.DataFrame, path) -> None:
    """Write a DataFrame to a .csv or .json file, creating folders if needed.

    Raises:
        DataWriteError: If the format is unsupported or the file cannot be written.
    """
    file_path = Path(path)
    extension = file_path.suffix.lower()

    if extension not in SUPPORTED_OUTPUT_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_OUTPUT_EXTENSIONS))
        raise DataWriteError(
            f"Unsupported output format '{extension}'. Supported formats: {supported}"
        )

    data = _format_dates(df)

    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        if extension == ".csv":
            data.to_csv(file_path, index=False)
        else:
            data.to_json(file_path, orient="records", indent=2, force_ascii=False)
    except OSError as exc:
        raise DataWriteError(f"Cannot write {file_path}: {exc}") from exc
        
    logger.info("Wrote %d rows to %s", len(df), file_path)