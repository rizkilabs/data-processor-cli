"""Transform cleaned DataFrames: statistics, filtering, and sorting."""

from __future__ import annotations

import logging
import operator
import re

import numpy as np
import pandas as pd

from data_processor.exceptions import TransformError
logger = logging.getLogger(__name__)

# Statistics reported by describe_numeric, in column order
STAT_NAMES = ["count", "mean", "std", "min", "q1", "median", "q3", "max"]

_COMPARISONS = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}

# Matches conditions such as "age>=30" or "region == 'North'"
_CONDITION_PATTERN = re.compile(r"^\s*([A-Za-z_]\w*)\s*(==|!=|>=|<=|>|<)\s*(.+?)\s*$")


def _resolve_column(df: pd.DataFrame, name: str) -> str:
    """Return the DataFrame column that matches a user-supplied name."""
    key = re.sub(r"\s+", "_", str(name).strip().lower())
    if key not in df.columns:
        raise TransformError(
            f"Column '{name}' not found. Available columns: {list(df.columns)}"
        )
    return key


def _resolve_numeric(df: pd.DataFrame, columns: list[str] | None) -> list[str]:
    """Return numeric column names; None means every numeric column."""
    if columns is None:
        return list(df.select_dtypes(include="number").columns)

    resolved = [_resolve_column(df, c) for c in columns]
    non_numeric = [c for c in resolved if not pd.api.types.is_numeric_dtype(df[c])]
    if non_numeric:
        raise TransformError(f"Columns are not numeric: {non_numeric}")
    return resolved


def describe_numeric(
    df: pd.DataFrame, columns: list[str] | None = None
) -> pd.DataFrame:
    """Compute summary statistics for numeric columns using NumPy.

    Missing values are ignored. The standard deviation is the sample
    standard deviation (ddof=1), which matches Pandas.
    """
    names = _resolve_numeric(df, columns)
    if not names:
        raise TransformError("No numeric columns to describe")

    rows = {}
    for name in names:
        values = df[name].dropna().to_numpy(dtype=float)

        stats = {stat: np.nan for stat in STAT_NAMES}
        stats["count"] = values.size

        if values.size > 0:
            q1, median, q3 = np.percentile(values, [25, 50, 75])
            stats.update(
                mean=values.mean(),
                min=values.min(),
                q1=q1,
                median=median,
                q3=q3,
                max=values.max(),
            )
            # The sample standard deviation needs at least two values
            if values.size > 1:
                stats["std"] = values.std(ddof=1)

        rows[name] = stats

    return pd.DataFrame.from_dict(rows, orient="index")


def _strip_quotes(text: str) -> str:
    """Remove one pair of matching quotes around a value."""
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    return text


def _convert_filter_value(series: pd.Series, column: str, symbol: str, raw: str):
    """Convert the right-hand side of a filter to the type of the column."""
    value_text = _strip_quotes(raw)

    if pd.api.types.is_datetime64_any_dtype(series):
        try:
            value = pd.Timestamp(value_text)
        except (ValueError, TypeError):
            value = pd.NaT
        if pd.isna(value):
            raise TransformError(
                f"Value '{value_text}' is not a valid date for column '{column}'"
            )
        return value

    if pd.api.types.is_numeric_dtype(series):
        try:
            return float(value_text)
        except ValueError as exc:
            raise TransformError(
                f"Value '{value_text}' is not a number for column '{column}'"
            ) from exc

    # Text columns only support equality checks
    if symbol not in ("==", "!="):
        raise TransformError(
            f"Operator '{symbol}' only works on number and date columns, "
            f"but '{column}' is text"
        )
    return value_text


def filter_rows(df: pd.DataFrame, conditions: list[str]) -> pd.DataFrame:
    """Keep only the rows that satisfy every condition (conditions are ANDed).

    Each condition looks like "column operator value", e.g. "age>=30",
    "region==North", or "order_date>=2023-03-01". Missing values never match.
    """
    result = df

    for text in conditions:
        match = _CONDITION_PATTERN.match(text)
        if not match:
            raise TransformError(
                f"Invalid filter '{text}'. "
                "Use the form: column operator value, for example age>=30"
            )

        raw_column, symbol, raw_value = match.groups()
        column = _resolve_column(result, raw_column)
        series = result[column]
        value = _convert_filter_value(series, column, symbol, raw_value)

                mask = series.notna() & _COMPARISONS[symbol](series, value)
        result = result[mask.fillna(False).astype(bool)]
        logger.debug("Filter '%s' kept %d rows", text, len(result))

    result = result.reset_index(drop=True)
    logger.info("Filtered %d rows down to %d", len(df), len(result))
    return result


def sort_rows(
    df: pd.DataFrame, column: str, descending: bool = False
) -> pd.DataFrame:
    """Sort rows by one column; missing values always go last."""
    name = _resolve_column(df, column)
    return df.sort_values(
        name, ascending=not descending, na_position="last", kind="stable"
    ).reset_index(drop=True)



# Aggregation functions supported by aggregate()
AGGREGATION_FUNCTIONS = ["count", "sum", "mean", "median", "min", "max", "std"]

# Scaling methods supported by normalize_columns()
SCALING_METHODS = ["minmax", "zscore"]


def parse_aggregation(text: str) -> tuple[str, str]:
    """Split a 'column:function' string, e.g. 'salary:mean'."""
    column, separator, func = text.partition(":")
    column, func = column.strip(), func.strip().lower()

    if not separator or not column or func not in AGGREGATION_FUNCTIONS:
        raise TransformError(
            f"Invalid aggregation '{text}'. Use column:function "
            f"with one of: {', '.join(AGGREGATION_FUNCTIONS)}"
        )
    return column, func


def aggregate(
    df: pd.DataFrame, group_by: list[str], metrics: list[str]
) -> pd.DataFrame:
    """Group rows and compute metrics such as 'quantity:sum'.

    Rows with a missing group key are left out of the result. Missing values
    inside a metric column are skipped. Output columns are named
    '<column>_<function>'.
    """
    if not group_by:
        raise TransformError("At least one group-by column is required")
    if not metrics:
        raise TransformError("At least one metric is required, e.g. salary:mean")

    keys = [_resolve_column(df, c) for c in group_by]

    named = {}
    for text in metrics:
        column, func = parse_aggregation(text)
        column = _resolve_column(df, column)

        if column in keys:
            raise TransformError(f"Column '{column}' cannot be both a group key and a metric")
        # Only 'count' makes sense on non-numeric columns
        if func != "count" and not pd.api.types.is_numeric_dtype(df[column]):
            raise TransformError(
                f"Function '{func}' needs a numeric column, but '{column}' is not numeric"
            )
        named[f"{column}_{func}"] = (column, func)

    grouped = df.groupby(keys, dropna=True).agg(**named).reset_index()
    logger.info("Aggregated %d rows into %d groups", len(df), len(grouped))
    return grouped

def find_outliers(
    df: pd.DataFrame, column: str, factor: float = 1.5
) -> pd.Series:
    """Flag outliers with the IQR rule and return a boolean Series.

    A value is an outlier if it is below Q1 - factor * IQR or above
    Q3 + factor * IQR. Missing values are never flagged.
    """
    if factor <= 0:
        raise TransformError("The outlier factor must be greater than zero")

    name = _resolve_numeric(df, [column])[0]
    series = df[name]
    values = series.dropna().to_numpy(dtype=float)
    if values.size == 0:
        return pd.Series(False, index=df.index)

    q1, q3 = np.percentile(values, [25, 75])
    spread = factor * (q3 - q1)
    return (series < q1 - spread) | (series > q3 + spread)


def normalize_columns(
    df: pd.DataFrame, columns: list[str], method: str = "minmax"
) -> pd.DataFrame:
    """Add scaled copies of numeric columns as '<column>_<method>'.

    minmax rescales values to the range 0..1; zscore centers them on the mean
    in units of standard deviation. Missing values stay missing, and a column
    with no spread is scaled to 0.
    """
    if method not in SCALING_METHODS:
        raise TransformError(
            f"Unknown scaling method '{method}'. Choose from: {', '.join(SCALING_METHODS)}"
        )

    result = df.copy()
    for name in _resolve_numeric(df, columns):
        values = df[name].to_numpy(dtype=float)
        scaled = np.full(values.shape, np.nan)
        valid = ~np.isnan(values)

        if valid.any():
            present = values[valid]
            if method == "minmax":
                low, spread = present.min(), present.max() - present.min()
                scaled[valid] = (present - low) / spread if spread > 0 else 0.0
            else:
                std = present.std(ddof=1) if present.size > 1 else 0.0
                scaled[valid] = (present - present.mean()) / std if std > 0 else 0.0

        result[f"{name}_{method}"] = scaled

    return result