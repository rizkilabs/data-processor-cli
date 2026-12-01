"""Clean raw DataFrames: whitespace, null tokens, duplicates, types, and missing values."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from data_processor.exceptions import CleaningError

logger = logging.getLogger(__name__)

# Text values treated as missing (compared case-insensitively)
NULL_TOKENS = {"", "n/a", "null", "none", "nan", "-"}

# Accepted date formats, tried in order (the first format that matches wins)
DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y"]

# Minimum share of non-null values that must parse as numbers
# for a text column to be auto-detected as numeric
NUMERIC_DETECTION_THRESHOLD = 0.5

NUMERIC_FILL_STRATEGIES = {"median", "mean", "zero", "none"}


@dataclass
class CleaningConfig:
    """Options that control how a dataset is cleaned."""

    # Rows with a missing value in any of these columns are dropped
    required_columns: list[str] = field(default_factory=list)
    # None means auto-detect; an explicit list (even an empty one) disables detection
    numeric_columns: list[str] | None = None
    date_columns: list[str] | None = None
    # How to fill missing numeric values: median, mean, zero, or none (keep NaN)
    numeric_fill: str = "median"
    # Replacement for missing text values; None keeps them as NaN
    text_fill: str | None = None


@dataclass
class CleaningReport:
    """Counts of what the cleaner changed, useful for logging and CLI output."""

    rows_before: int = 0
    rows_after: int = 0
    empty_rows_removed: int = 0
    duplicates_removed: int = 0
    invalid_numeric_values: int = 0
    invalid_dates: int = 0
    rows_missing_required: int = 0
    missing_values_filled: int = 0


def _normalize_name(name) -> str:
    """Lowercase a column name, trim it, and replace spaces with underscores."""
    return re.sub(r"\s+", "_", str(name).strip().lower())


def _text_columns(df: pd.DataFrame) -> list[str]:
    """Return the columns that hold text (everything except numbers, bools, dates)."""
    return list(df.select_dtypes(exclude=["number", "bool", "datetime"]).columns)


def _check_columns(df: pd.DataFrame, columns: list[str]) -> None:
    """Raise a clear error if any requested column is not in the DataFrame."""
    unknown = [c for c in columns if c not in df.columns]
    if unknown:
        raise CleaningError(f"Columns not found in dataset: {unknown}")


def normalize_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of the DataFrame with normalized column names.

    Raises:
        CleaningError: If two columns end up with the same name, e.g. 'Name' and 'name'.
    """
    names = [_normalize_name(c) for c in df.columns]
    duplicated = sorted({name for name in names if names.count(name) > 1})
    if duplicated:
        raise CleaningError(
            f"Duplicate column names after normalization: {duplicated}"
        )

    df = df.copy()
    df.columns = names
    return df


def standardize_text(df: pd.DataFrame) -> pd.DataFrame:
    """Trim whitespace in text columns and turn null-like tokens into NaN."""
    df = df.copy()
    for col in _text_columns(df):
        stripped = df[col].map(lambda v: v.strip() if isinstance(v, str) else v)
        is_null = stripped.map(lambda v: isinstance(v, str) and v.lower() in NULL_TOKENS)
        df[col] = stripped.mask(is_null, np.nan)
    return df


def detect_numeric_columns(df: pd.DataFrame, exclude: list[str]) -> list[str]:
    """Find text columns where most non-null values look like numbers."""
    detected = []
    for col in _text_columns(df):
        if col in exclude:
            continue
        values = df[col].dropna()
        if values.empty:
            continue
        parsed = pd.to_numeric(values, errors="coerce")
        if parsed.notna().mean() >= NUMERIC_DETECTION_THRESHOLD:
            detected.append(col)
    return detected


def detect_date_columns(df: pd.DataFrame) -> list[str]:
    """Treat any column whose name contains 'date' as a date column."""
    return [c for c in df.columns if "date" in c]


def convert_numeric(df: pd.DataFrame, columns: list[str]) -> tuple[pd.DataFrame, int]:
    """Convert columns to numbers; invalid values become NaN.

    Returns the new DataFrame and the number of values that could not be parsed.
    """
    df = df.copy()
    invalid = 0
    for col in columns:
        had_value = df[col].notna()
        df[col] = pd.to_numeric(df[col], errors="coerce")
        invalid += int((had_value & df[col].isna()).sum())
    return df, invalid


def parse_dates(series: pd.Series) -> pd.Series:
    """Parse a column using DATE_FORMATS; unparseable values become NaT."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series

    text = series.astype("string")
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    for fmt in DATE_FORMATS:
        # Only try the next format on values that are still unparsed
        pending = parsed.isna() & text.notna()
        if not pending.any():
            break
        parsed.loc[pending] = pd.to_datetime(text[pending], format=fmt, errors="coerce")
    return parsed


def convert_dates(df: pd.DataFrame, columns: list[str]) -> tuple[pd.DataFrame, int]:
    """Convert columns to datetimes; invalid dates become NaT.

    Returns the new DataFrame and the number of values that could not be parsed.
    """
    df = df.copy()
    invalid = 0
    for col in columns:
        had_value = df[col].notna()
        df[col] = parse_dates(df[col])
        invalid += int((had_value & df[col].isna()).sum())
    return df, invalid


def fill_missing(
    df: pd.DataFrame, numeric_fill: str, text_fill: str | None
) -> tuple[pd.DataFrame, int]:
    """Fill missing numeric and text values; returns the DataFrame and fill count."""
    df = df.copy()
    filled = 0

    if numeric_fill != "none":
        for col in df.select_dtypes(include="number").columns:
            missing = df[col].isna()
            if not missing.any():
                continue
            if missing.all():
                # There is nothing to base a fill value on
                logger.warning("Column '%s' has no values, so it cannot be filled", col)
                continue

            values = df[col].to_numpy(dtype=float)
            if numeric_fill == "median":
                fill_value = np.nanmedian(values)
            elif numeric_fill == "mean":
                fill_value = np.nanmean(values)
            else:  # "zero"
                fill_value = 0.0

            df.loc[missing, col] = fill_value
            count = int(missing.sum())
            filled += count
            logger.debug(
                "Filled %d missing values in '%s' with %s (%s)",
                count, col, fill_value, numeric_fill,
            )

    if text_fill is not None:
        for col in _text_columns(df):
            missing_count = int(df[col].isna().sum())
            if missing_count:
                df[col] = df[col].fillna(text_fill)
                filled += missing_count
                logger.debug("Filled %d missing text values in '%s'", missing_count, col)

    return df, filled


def clean_dataset(
    df: pd.DataFrame, config: CleaningConfig | None = None
) -> tuple[pd.DataFrame, CleaningReport]:
    """Run the full cleaning pipeline and return the cleaned data with a report."""
    config = config or CleaningConfig()
    if config.numeric_fill not in NUMERIC_FILL_STRATEGIES:
        raise CleaningError(
            f"Invalid numeric_fill '{config.numeric_fill}'. "
            f"Choose from: {sorted(NUMERIC_FILL_STRATEGIES)}"
        )

    report = CleaningReport(rows_before=len(df))
    logger.info("Cleaning %d rows (numeric fill: %s)", len(df), config.numeric_fill)

    df = normalize_column_names(df)
    df = standardize_text(df)

    # Remove rows where every value is missing
    before = len(df)
    df = df.dropna(how="all")
    report.empty_rows_removed = before - len(df)

    # Remove exact duplicate rows, keeping the first occurrence
    before = len(df)
    df = df.drop_duplicates()
    report.duplicates_removed = before - len(df)
    logger.info(
        "Removed %d empty rows and %d duplicate rows",
        report.empty_rows_removed,
        report.duplicates_removed,
    )

    # Resolve which columns are dates and which are numeric
    if config.date_columns is None:
        date_columns = detect_date_columns(df)
    else:
        date_columns = [_normalize_name(c) for c in config.date_columns]
        _check_columns(df, date_columns)

    if config.numeric_columns is None:
        numeric_columns = detect_numeric_columns(df, exclude=date_columns)
    else:
        numeric_columns = [_normalize_name(c) for c in config.numeric_columns]
        _check_columns(df, numeric_columns)

    logger.debug("Date columns: %s", date_columns)
    logger.debug("Numeric columns: %s", numeric_columns)

    df, report.invalid_dates = convert_dates(df, date_columns)
    df, report.invalid_numeric_values = convert_numeric(df, numeric_columns)
    if report.invalid_dates or report.invalid_numeric_values:
        logger.info(
            "Found %d invalid dates and %d invalid numbers (set to missing)",
            report.invalid_dates,
            report.invalid_numeric_values,
        )

    # Drop rows that are missing a required value
    required = [_normalize_name(c) for c in config.required_columns]
    if required:
        _check_columns(df, required)
        before = len(df)
        df = df.dropna(subset=required)
        report.rows_missing_required = before - len(df)
        logger.info("Dropped %d rows missing required values", report.rows_missing_required)

    df, report.missing_values_filled = fill_missing(
        df, config.numeric_fill, config.text_fill
    )

    report.rows_after = len(df)
    logger.info(
        "Cleaning finished: %d rows kept out of %d", report.rows_after, report.rows_before
    )
    return df.reset_index(drop=True), report