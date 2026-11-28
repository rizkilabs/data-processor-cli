"""Tests for the validator."""

import numpy as np
import pandas as pd
import pytest

from data_processor.exceptions import ValidationError
from data_processor.rules_loader import load_rules
from data_processor.validator import (
    allowed_values,
    date_range,
    email_format,
    not_null,
    numeric_range,
    split_by_validity,
    unique,
    validate_dataset,
)


def violating_rows(df, rule):
    """Return the row positions that break a single rule."""
    return [issue.row for issue in validate_dataset(df, [rule]).issues]


# --- Individual rules ---------------------------------------------------------


def test_not_null():
    df = pd.DataFrame({"a": [1, None, 3]})
    assert violating_rows(df, not_null("a")) == [1]


def test_unique_flags_only_repeated_occurrences_and_ignores_missing():
    df = pd.DataFrame({"a": [1, 2, 1, None, None]})
    assert violating_rows(df, unique("a")) == [2]


def test_email_format_skips_missing_values():
    df = pd.DataFrame({"a": ["a@b.com", "bad", "x@y", None]})
    assert violating_rows(df, email_format("a")) == [1, 2]


def test_numeric_range_with_both_bounds():
    df = pd.DataFrame({"a": [10, -1, 200, np.nan]})
    assert violating_rows(df, numeric_range("a", 0, 120)) == [1, 2]


def test_numeric_range_with_only_a_minimum():
    df = pd.DataFrame({"a": [10, -1, 200]})
    assert violating_rows(df, numeric_range("a", min_value=0)) == [1]


def test_numeric_range_flags_text_that_is_not_a_number():
    df = pd.DataFrame({"a": ["10", "abc", None]})
    assert violating_rows(df, numeric_range("a", 0, 120)) == [1]


def test_date_range():
    dates = pd.to_datetime(["2023-01-01", "1999-12-31", "2100-01-01", None])
    df = pd.DataFrame({"d": dates})
    rule = date_range("d", "2000-01-01", "2030-01-01")
    assert violating_rows(df, rule) == [1, 2]


def test_date_range_accepts_today_as_upper_bound():
    df = pd.DataFrame({"d": pd.to_datetime(["2023-01-01", "2999-01-01"])})
    assert violating_rows(df, date_range("d", max_date="today")) == [1]


def test_date_range_flags_values_that_are_not_dates():
    df = pd.DataFrame({"d": ["2023-01-01", None]})
    assert violating_rows(df, date_range("d", "2000-01-01")) == [0]


def test_allowed_values():
    df = pd.DataFrame({"a": ["a", "b", "c", None]})
    assert violating_rows(df, allowed_values("a", ["a", "b"])) == [2]


def test_rule_factories_reject_bad_options():
    with pytest.raises(ValueError):
        allowed_values("a", [])
    with pytest.raises(ValueError):
        numeric_range("a", min_value="abc")


# --- validate_dataset ---------------------------------------------------------


def test_unknown_column_raises():
    df = pd.DataFrame({"a": [1]})
    with pytest.raises(ValidationError, match="unknown column 'ghost'"):
        validate_dataset(df, [not_null("ghost")])


def test_no_rules_raises():
    with pytest.raises(ValidationError, match="No validation rules"):
        validate_dataset(pd.DataFrame({"a": [1]}), [])


def test_result_helpers():
    df = pd.DataFrame({"a": [1, None, 3], "b": ["x", "y", "bad"]})
    result = validate_dataset(df, [not_null("a"), email_format("b")])

    assert not result.is_valid
    assert result.invalid_rows == [0, 1, 2]
    assert result.summary() == {"a.not_null": 1, "b.email": 3}
    assert list(result.to_dataframe().columns) == [
        "row", "column", "value", "rule", "message",
    ]


def test_valid_dataset_has_empty_report():
    df = pd.DataFrame({"a": [1, 2]})
    result = validate_dataset(df, [not_null("a")])

    assert result.is_valid
    assert result.invalid_rows == []
    assert result.to_dataframe().empty


def test_split_by_validity():
    df = pd.DataFrame({"a": [1, None, 3]})
    result = validate_dataset(df, [not_null("a")])
    valid, invalid = split_by_validity(df, result)

    assert valid["a"].tolist() == [1.0, 3.0]
    assert len(invalid) == 1


def test_split_rejects_result_from_another_dataframe():
    df = pd.DataFrame({"a": [1, None, 3]})
    result = validate_dataset(df, [not_null("a")])

    with pytest.raises(ValidationError, match="different DataFrame"):
        split_by_validity(df.head(2), result)


# --- Sample data ----------------------------------------------------------------


def test_sample_users_against_sample_rules(users_clean, rules_file):
    result = validate_dataset(users_clean, load_rules(rules_file))

    assert len(result.issues) == 6
    assert result.invalid_rows == [1, 2, 4, 5]
    assert result.summary() == {
        "age.not_null": 1,
        "age.range": 1,
        "email.email": 1,
        "email.not_null": 1,
        "join_date.not_null": 1,
        "name.not_null": 1,
    }

    valid, invalid = split_by_validity(users_clean, result)
    assert sorted(valid["id"]) == [1, 4]  # Alice and David
    assert len(invalid) == 4