"""Tests for statistics, filtering, sorting, aggregation, outliers, and scaling."""

import numpy as np
import pandas as pd
import pytest

from data_processor.exceptions import TransformError
from data_processor.transformer import (
    aggregate,
    describe_numeric,
    filter_rows,
    find_outliers,
    normalize_columns,
    sort_rows,
)


# --- describe_numeric -----------------------------------------------------------


def test_describe_age(users_clean):
    stats = describe_numeric(users_clean, ["age"]).loc["age"]

    assert stats["count"] == 5  # one missing value is ignored
    assert stats["mean"] == pytest.approx(25.6)
    assert stats["std"] == pytest.approx(17.883, abs=0.001)
    assert stats["min"] == -5
    assert stats["q1"] == 28
    assert stats["median"] == 29
    assert stats["q3"] == 35
    assert stats["max"] == 41


def test_describe_salary(users_clean):
    stats = describe_numeric(users_clean, ["salary"]).loc["salary"]

    assert stats["count"] == 4
    assert stats["mean"] == pytest.approx(5250)
    assert stats["std"] == pytest.approx(714.14, abs=0.01)
    assert stats["q1"] == pytest.approx(4875)
    assert stats["median"] == pytest.approx(5150)
    assert stats["q3"] == pytest.approx(5525)


def test_describe_defaults_to_all_numeric_columns(users_clean):
    assert list(describe_numeric(users_clean).index) == ["id", "age", "salary"]


def test_describe_column_without_values():
    stats = describe_numeric(pd.DataFrame({"a": [np.nan, np.nan]})).loc["a"]

    assert stats["count"] == 0
    assert np.isnan(stats["mean"])


def test_describe_single_value_has_no_std():
    stats = describe_numeric(pd.DataFrame({"a": [5.0]})).loc["a"]

    assert stats["mean"] == 5.0
    assert np.isnan(stats["std"])


def test_describe_errors(users_clean):
    with pytest.raises(TransformError, match="not numeric"):
        describe_numeric(users_clean, ["name"])
    with pytest.raises(TransformError, match="not found"):
        describe_numeric(users_clean, ["ghost"])
    with pytest.raises(TransformError, match="No numeric columns"):
        describe_numeric(pd.DataFrame({"a": ["x", "y"]}))


# --- filter_rows ---------------------------------------------------------------


def test_filter_numeric_ignores_missing_values(users_clean):
    result = filter_rows(users_clean, ["age>=30"])
    assert sorted(result["id"]) == [3, 4]  # Bob has no age, so he never matches


def test_filter_number_on_sales(sales_clean):
    assert len(filter_rows(sales_clean, ["unit_price>=100"])) == 4


def test_filter_date(sales_clean):
    assert len(filter_rows(sales_clean, ["order_date>=2023-03-01"])) == 5


def test_filter_text_and_combined_conditions(sales_clean):
    result = filter_rows(sales_clean, ["category==Electronics", "region==North"])
    assert sorted(result["order_id"]) == [1001, 1006]


def test_filter_accepts_quoted_values_and_any_column_case(sales_clean):
    result = filter_rows(sales_clean, ['Region == "North"'])
    assert len(result) == 4


def test_filter_not_equal(sales_clean):
    assert len(filter_rows(sales_clean, ["region!=North"])) == 6


def test_filter_can_return_no_rows(sales_clean):
    assert filter_rows(sales_clean, ["quantity>100"]).empty


@pytest.mark.parametrize(
    "condition, message",
    [
        ("quantity>abc", "is not a number"),
        ("order_date>=notadate", "not a valid date"),
        ("region>North", "only works on number and date columns"),
        ("ghost==1", "not found"),
        ("quantity", "Invalid filter"),
        ("5>quantity", "Invalid filter"),
    ],
)
def test_filter_errors(sales_clean, condition, message):
    with pytest.raises(TransformError, match=message):
        filter_rows(sales_clean, [condition])


# --- sort_rows -------------------------------------------------------------------


def test_sort_descending_puts_missing_values_last(users_clean):
    result = sort_rows(users_clean, "salary", descending=True)
    # David, Frank, Alice, Bob, then Carol and Eve (no salary) in original order
    assert result["id"].tolist() == [4, 6, 1, 2, 3, 5]


def test_sort_ascending(users_clean):
    result = sort_rows(users_clean, "salary")
    assert result["id"].tolist()[:4] == [2, 1, 6, 4]


def test_sort_unknown_column(users_clean):
    with pytest.raises(TransformError, match="not found"):
        sort_rows(users_clean, "ghost")


# --- aggregate -------------------------------------------------------------------


def test_aggregate_sales_by_region(sales_clean):
    result = aggregate(
        sales_clean,
        ["region"],
        ["quantity:sum", "unit_price:mean", "order_id:count"],
    ).set_index("region")

    assert result.loc["East", "quantity_sum"] == 13
    assert result.loc["East", "unit_price_mean"] == pytest.approx(157.5)  # N/A skipped
    assert result.loc["East", "order_id_count"] == 3
    assert result.loc["North", "quantity_sum"] == 18
    assert result.loc["North", "unit_price_mean"] == pytest.approx(75.75)
    assert result.loc["South", "quantity_sum"] == 9  # the missing quantity is skipped
    assert result.loc["South", "unit_price_mean"] == pytest.approx(54.0)


def test_aggregate_leaves_out_rows_with_missing_group_key():
    df = pd.DataFrame({"g": ["a", "a", None], "v": [1, 2, 3]})
    result = aggregate(df, ["g"], ["v:sum"])

    assert result["g"].tolist() == ["a"]
    assert result["v_sum"].tolist() == [3]


@pytest.mark.parametrize(
    "group_by, metrics, message",
    [
        ([], ["quantity:sum"], "group-by column"),
        (["region"], [], "At least one metric"),
        (["region"], ["category:sum"], "needs a numeric column"),
        (["region"], ["quantity"], "Invalid aggregation"),
        (["region"], ["quantity:median2"], "Invalid aggregation"),
        (["region"], ["region:count"], "both a group key and a metric"),
        (["ghost"], ["quantity:sum"], "not found"),
    ],
)
def test_aggregate_errors(sales_clean, group_by, metrics, message):
    with pytest.raises(TransformError, match=message):
        aggregate(sales_clean, group_by, metrics)


# --- find_outliers ---------------------------------------------------------------


def test_outliers_use_iqr_rule(users_clean):
    mask = find_outliers(users_clean, "age")
    assert users_clean[mask]["id"].tolist() == [5]  # Eve, age -5


def test_outlier_factor_must_be_positive(users_clean):
    with pytest.raises(TransformError, match="greater than zero"):
        find_outliers(users_clean, "age", factor=0)


# --- normalize_columns -------------------------------------------------------------


def test_minmax_scaling_keeps_missing_values(users_clean):
    result = normalize_columns(users_clean, ["salary"], "minmax").set_index("id")

    assert result.loc[2, "salary_minmax"] == pytest.approx(0.0)  # Bob, lowest
    assert result.loc[4, "salary_minmax"] == pytest.approx(1.0)  # David, highest
    assert result.loc[1, "salary_minmax"] == pytest.approx(500 / 1700)
    assert np.isnan(result.loc[3, "salary_minmax"])  # Carol has no salary
    assert "salary_minmax" not in users_clean.columns  # the input is unchanged


def test_zscore_scaling_is_centered(users_clean):
    result = normalize_columns(users_clean, ["salary"], "zscore")
    assert result["salary_zscore"].mean() == pytest.approx(0.0, abs=1e-9)


def test_constant_column_is_scaled_to_zero():
    result = normalize_columns(pd.DataFrame({"a": [3.0, 3.0]}), ["a"], "minmax")
    assert result["a_minmax"].tolist() == [0.0, 0.0]


def test_unknown_scaling_method(users_clean):
    with pytest.raises(TransformError, match="Unknown scaling method"):
        normalize_columns(users_clean, ["salary"], "magic")