"""Tests for the data cleaner."""

import numpy as np
import pandas as pd
import pytest

from data_processor.cleaner import (
    CleaningConfig,
    clean_dataset,
    normalize_column_names,
    parse_dates,
    standardize_text,
)
from data_processor.exceptions import CleaningError
from data_processor.reader import read_dataset

NO_FILL = CleaningConfig(numeric_fill="none")


@pytest.fixture
def users_raw(users_csv):
    return read_dataset(users_csv)


# --- Small building blocks ---------------------------------------------------


def test_normalize_column_names():
    df = pd.DataFrame([[1, 2]], columns=[" Join Date ", "Unit  Price"])
    assert list(normalize_column_names(df).columns) == ["join_date", "unit_price"]


def test_duplicate_column_names_after_normalization():
    df = pd.DataFrame([[1, 2]], columns=["Name", "name"])
    with pytest.raises(CleaningError, match="Duplicate column names"):
        normalize_column_names(df)


def test_standardize_text_trims_and_converts_null_tokens():
    df = pd.DataFrame({"a": ["  x  ", "N/A", " ", "null", "-", "None"]})
    result = standardize_text(df)["a"]

    assert result.notna().sum() == 1
    assert result.dropna().iloc[0] == "x"


def test_parse_dates_supports_multiple_formats():
    series = pd.Series(["2023-01-15", "15/04/2023", "2023-02-30", "not a date", None])
    parsed = parse_dates(series)

    assert parsed.notna().tolist() == [True, True, False, False, False]
    assert parsed.iloc[1] == pd.Timestamp("2023-04-15")


# --- Full pipeline on the sample data ---------------------------------------


def test_report_for_messy_csv(users_raw):
    cleaned, report = clean_dataset(users_raw, NO_FILL)

    assert report.rows_before == 8
    assert report.rows_after == 6
    assert report.empty_rows_removed == 0
    assert report.duplicates_removed == 2
    assert report.invalid_numeric_values == 2  # "thirty" and "abc"
    assert report.invalid_dates == 1  # 2023-02-30
    assert report.rows_missing_required == 0
    assert report.missing_values_filled == 0
    assert len(cleaned) == report.rows_after


def test_cleaned_values_and_types(users_raw):
    cleaned, _ = clean_dataset(users_raw, NO_FILL)

    assert pd.api.types.is_numeric_dtype(cleaned["age"])
    assert pd.api.types.is_numeric_dtype(cleaned["salary"])
    assert pd.api.types.is_datetime64_any_dtype(cleaned["join_date"])
    assert cleaned["id"].dtype.kind == "i"

    assert "David Lee" in cleaned["name"].tolist()  # whitespace trimmed

    david = cleaned[cleaned["id"] == 4].iloc[0]
    assert david["join_date"] == pd.Timestamp("2023-04-15")  # DD/MM/YYYY parsed

    bob = cleaned[cleaned["id"] == 2].iloc[0]
    assert pd.isna(bob["age"])  # "thirty" became missing
    assert pd.isna(bob["join_date"])  # 2023-02-30 became missing


def test_input_is_not_modified(users_raw):
    before = users_raw.copy()
    clean_dataset(users_raw, NO_FILL)
    pd.testing.assert_frame_equal(users_raw, before)


def test_clean_json_dataset(users_json):
    cleaned, report = clean_dataset(read_dataset(users_json), NO_FILL)

    assert report.rows_before == 5
    assert report.duplicates_removed == 1
    assert report.invalid_numeric_values == 1
    assert report.invalid_dates == 1
    assert report.rows_after == 4
    assert len(cleaned) == 4


# --- Filling missing values -------------------------------------------------


def test_median_fill(users_raw):
    cleaned, report = clean_dataset(users_raw, CleaningConfig(numeric_fill="median"))

    assert report.missing_values_filled == 3
    assert cleaned["age"].isna().sum() == 0
    assert cleaned["salary"].isna().sum() == 0

    bob = cleaned[cleaned["id"] == 2].iloc[0]
    assert bob["age"] == 29  # median of 28, 29, 35, 41, -5
    carol = cleaned[cleaned["id"] == 3].iloc[0]
    assert carol["salary"] == 5150  # median of 4500, 5000, 5300, 6200


def test_mean_fill():
    df = pd.DataFrame({"v": [1.0, 3.0, np.nan]})
    cleaned, report = clean_dataset(df, CleaningConfig(numeric_fill="mean"))

    assert cleaned["v"].tolist() == [1.0, 3.0, 2.0]
    assert report.missing_values_filled == 1


def test_zero_fill(users_raw):
    cleaned, report = clean_dataset(users_raw, CleaningConfig(numeric_fill="zero"))

    assert report.missing_values_filled == 3
    assert cleaned[cleaned["id"] == 2].iloc[0]["age"] == 0


def test_text_fill(users_raw):
    config = CleaningConfig(numeric_fill="none", text_fill="unknown")
    cleaned, report = clean_dataset(users_raw, config)

    assert report.missing_values_filled == 2  # one missing name, one missing email
    assert cleaned["name"].isna().sum() == 0
    assert cleaned["email"].isna().sum() == 0
    assert "unknown" in cleaned["email"].tolist()


def test_column_without_values_is_not_filled():
    df = pd.DataFrame({"a": [1, 2], "b": [np.nan, np.nan]})
    cleaned, report = clean_dataset(df, CleaningConfig(numeric_fill="median"))

    assert cleaned["b"].isna().all()
    assert report.missing_values_filled == 0


# --- Empty rows and duplicates ------------------------------------------------


def test_removes_completely_empty_rows():
    df = pd.DataFrame({"a": [1, None, 3], "b": ["x", None, "z"]})
    cleaned, report = clean_dataset(df, NO_FILL)

    assert report.empty_rows_removed == 1
    assert len(cleaned) == 2


def test_rows_differing_only_by_whitespace_are_duplicates():
    df = pd.DataFrame({"name": ["Ann", " Ann "], "v": [1, 1]})
    cleaned, report = clean_dataset(df, NO_FILL)

    assert report.duplicates_removed == 1
    assert len(cleaned) == 1


# --- Required columns and explicit column lists ----------------------------


def test_required_columns_drop_incomplete_rows(users_raw):
    config = CleaningConfig(required_columns=["id", "email"], numeric_fill="none")
    cleaned, report = clean_dataset(users_raw, config)

    assert report.rows_missing_required == 1  # Carol has no email
    assert report.rows_after == 5
    assert 3 not in cleaned["id"].tolist()


def test_explicit_numeric_columns_override_detection(users_raw):
    config = CleaningConfig(numeric_columns=["salary"], numeric_fill="none")
    cleaned, report = clean_dataset(users_raw, config)

    assert pd.api.types.is_numeric_dtype(cleaned["salary"])
    assert not pd.api.types.is_numeric_dtype(cleaned["age"])
    assert report.invalid_numeric_values == 1  # only "abc"


def test_empty_date_columns_disables_date_detection(users_raw):
    config = CleaningConfig(date_columns=[], numeric_fill="none")
    cleaned, report = clean_dataset(users_raw, config)

    assert report.invalid_dates == 0
    assert not pd.api.types.is_datetime64_any_dtype(cleaned["join_date"])


# --- Errors -------------------------------------------------------------------


def test_unknown_required_column(users_raw):
    config = CleaningConfig(required_columns=["ghost"])
    with pytest.raises(CleaningError, match="Columns not found"):
        clean_dataset(users_raw, config)


def test_unknown_numeric_column(users_raw):
    config = CleaningConfig(numeric_columns=["ghost"])
    with pytest.raises(CleaningError, match="Columns not found"):
        clean_dataset(users_raw, config)


def test_invalid_fill_strategy(users_raw):
    with pytest.raises(CleaningError, match="Invalid numeric_fill"):
        clean_dataset(users_raw, CleaningConfig(numeric_fill="magic"))