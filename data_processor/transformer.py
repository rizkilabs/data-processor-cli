"""Transform cleaned DataFrames: statistics, filtering, and sorting."""

from __future__ import annotations

import operator
import re

import numpy as np
import pandas as pd

from data_processor.exceptions import TransformError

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

    return result.reset_index(drop=True)


def sort_rows(
    df: pd.DataFrame, column: str, descending: bool = False
) -> pd.DataFrame:
    """Sort rows by one column; missing values always go last."""
    name = _resolve_column(df, column)
    return df.sort_values(
        name, ascending=not descending, na_position="last", kind="stable"
    ).reset_index(drop=True)