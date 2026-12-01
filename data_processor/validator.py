"""Validate cleaned DataFrames against column rules and report every violation."""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import asdict, dataclass, field
from numbers import Real
from typing import Callable, Iterable

import numpy as np
import pandas as pd

from data_processor.exceptions import ValidationError

logger = logging.getLogger(__name__)

# Simple email check: text@domain.tld with no spaces
EMAIL_PATTERN = r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}"


@dataclass(frozen=True)
class Rule:
    """A check on one column.

    find_violations receives the column and returns a boolean Series
    that is True for every value that breaks the rule.
    """

    name: str
    column: str
    message: str
    find_violations: Callable[[pd.Series], pd.Series]


@dataclass(frozen=True)
class ValidationIssue:
    """One value that broke one rule. `row` is the 0-based row position."""

    row: int
    column: str
    value: object
    rule: str
    message: str


@dataclass
class ValidationResult:
    """All issues found in a dataset."""

    total_rows: int
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.issues

    @property
    def invalid_rows(self) -> list[int]:
        """Sorted positions of rows that have at least one issue."""
        return sorted({issue.row for issue in self.issues})

    def summary(self) -> dict[str, int]:
        """Count issues per 'column.rule' pair."""
        return dict(Counter(f"{i.column}.{i.rule}" for i in self.issues))

    def to_dataframe(self) -> pd.DataFrame:
        """Return the issues as a DataFrame, ordered by row."""
        columns = ["row", "column", "value", "rule", "message"]
        ordered = sorted(self.issues, key=lambda issue: issue.row)
        return pd.DataFrame([asdict(i) for i in ordered], columns=columns)


def _no_violations(series: pd.Series) -> pd.Series:
    """Return a mask with no violations (all False)."""
    return pd.Series(False, index=series.index)


def _check_number(value, label: str) -> None:
    """Raise ValueError if a bound is set but is not a plain number."""
    if value is not None and (isinstance(value, bool) or not isinstance(value, Real)):
        raise ValueError(f"{label} must be a number, got {value!r}")


def _describe_bounds(low, high) -> str:
    """Build a readable bounds phrase for error messages."""
    if low is not None and high is not None:
        return f"between {low} and {high}"
    if low is not None:
        return f"at least {low}"
    if high is not None:
        return f"at most {high}"
    return ""


def _to_timestamp(value) -> pd.Timestamp | None:
    """Convert a bound to a Timestamp; the string 'today' means the current date."""
    if value is None:
        return None
    if isinstance(value, str) and value.lower() == "today":
        return pd.Timestamp.today().normalize()
    return pd.Timestamp(value)


# Rule factories. Every rule except not_null skips missing values,
# so "missing" and "invalid" are reported separately.


def not_null(column: str) -> Rule:
    """The column must have a value in every row."""
    return Rule("not_null", column, "value is required", lambda s: s.isna())


def unique(column: str) -> Rule:
    """Values must not repeat. Only repeated occurrences are flagged."""
    return Rule(
        "unique",
        column,
        "duplicate value",
        lambda s: s.notna() & s.duplicated(keep="first"),
    )


def email_format(column: str) -> Rule:
    """Values must look like an email address."""

    def find(series: pd.Series) -> pd.Series:
        matches = (
            series.astype("string")
            .str.fullmatch(EMAIL_PATTERN)
            .fillna(False)
            .astype(bool)
        )
        return series.notna() & ~matches

    return Rule("email", column, "invalid email format", find)


def numeric_range(column: str, min_value=None, max_value=None) -> Rule:
    """Values must be numbers, optionally within [min_value, max_value]."""
    _check_number(min_value, "min")
    _check_number(max_value, "max")

    def find(series: pd.Series) -> pd.Series:
        numbers = pd.to_numeric(series, errors="coerce")
        # Present but not parseable as a number
        violations = series.notna() & numbers.isna()
        if min_value is not None:
            violations |= numbers < min_value
        if max_value is not None:
            violations |= numbers > max_value
        return violations

    message = f"must be a number {_describe_bounds(min_value, max_value)}".strip()
    return Rule("range", column, message, find)


def date_range(column: str, min_date=None, max_date=None) -> Rule:
    """Values must be dates, optionally within [min_date, max_date].

    A bound can be a date string such as '2020-01-01' or the word 'today'.
    """
    low = _to_timestamp(min_date)
    high = _to_timestamp(max_date)

    def find(series: pd.Series) -> pd.Series:
        # The cleaner converts dates first, so any leftover text is not a valid date
        if not pd.api.types.is_datetime64_any_dtype(series):
            return series.notna()
        violations = _no_violations(series)
        if low is not None:
            violations |= series < low
        if high is not None:
            violations |= series > high
        return violations

    description = _describe_bounds(
        low.date() if low is not None else None,
        high.date() if high is not None else None,
    )
    message = f"must be a valid date {description}".strip()
    return Rule("date_range", column, message, find)


def allowed_values(column: str, allowed) -> Rule:
    """Values must be one of an allowed set."""
    if not isinstance(allowed, (list, tuple, set)) or not allowed:
        raise ValueError("allowed_values needs a non-empty list of values")
    allowed_list = list(allowed)
    return Rule(
        "allowed_values",
        column,
        f"must be one of {allowed_list}",
        lambda s: s.notna() & ~s.isin(allowed_list),
    )


def validate_dataset(df: pd.DataFrame, rules: Iterable[Rule]) -> ValidationResult:
    """Apply every rule to the DataFrame and collect all issues."""
    rules = list(rules)
    if not rules:
        raise ValidationError("No validation rules were provided")

    logger.info("Validating %d rows against %d rules", len(df), len(rules))
    result = ValidationResult(total_rows=len(df))

    for rule in rules:
        if rule.column not in df.columns:
            raise ValidationError(
                f"Rule '{rule.name}' refers to unknown column '{rule.column}'. "
                f"Available columns: {list(df.columns)}"
            )

        column = df[rule.column]
        try:
            violations = rule.find_violations(column).to_numpy(dtype=bool)
        except (TypeError, ValueError) as exc:
            raise ValidationError(
                f"Rule '{rule.name}' failed on column '{rule.column}': {exc}"
            ) from exc

        logger.debug(
            "Rule '%s' on column '%s': %d violations",
            rule.name, rule.column, int(violations.sum()),
        )

        for position in np.flatnonzero(violations):
            result.issues.append(
                ValidationIssue(
                    row=int(position),
                    column=rule.column,
                    value=column.iloc[position],
                    rule=rule.name,
                    message=rule.message,
                )
            )

    logger.info(
        "Validation finished: %d issues in %d rows",
        len(result.issues),
        len(result.invalid_rows),
    )
    return result


def split_by_validity(
    df: pd.DataFrame, result: ValidationResult
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split a DataFrame into (valid_rows, invalid_rows) using a validation result."""
    if result.total_rows != len(df):
        raise ValidationError("The validation result belongs to a different DataFrame")

    invalid_mask = np.zeros(len(df), dtype=bool)
    invalid_mask[np.array(result.invalid_rows, dtype=int)] = True
    return df[~invalid_mask], df[invalid_mask]