"""Tests for loading validation rules from JSON."""

import json

import pytest

from data_processor.exceptions import RuleConfigError
from data_processor.rules_loader import build_rule, load_rules


def write_rules(tmp_path, content):
    path = tmp_path / "rules.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    return path


def test_loads_sample_rules(rules_file):
    assert len(load_rules(rules_file)) == 10


def test_builds_every_supported_rule_type(tmp_path):
    path = write_rules(
        tmp_path,
        [
            {"column": "a", "rule": "not_null"},
            {"column": "a", "rule": "unique"},
            {"column": "a", "rule": "email"},
            {"column": "a", "rule": "range", "min": 0, "max": 10},
            {"column": "a", "rule": "date_range", "min": "2000-01-01", "max": "today"},
            {"column": "a", "rule": "allowed_values", "values": ["x", "y"]},
        ],
    )
    names = [rule.name for rule in load_rules(path)]
    assert names == ["not_null", "unique", "email", "range", "date_range", "allowed_values"]


def test_unknown_rule_type(tmp_path):
    path = write_rules(tmp_path, [{"column": "a", "rule": "magic"}])
    with pytest.raises(RuleConfigError, match="Unknown rule type 'magic'"):
        load_rules(path)


def test_missing_file(tmp_path):
    with pytest.raises(RuleConfigError, match="Rules file not found"):
        load_rules(tmp_path / "nope.json")


def test_invalid_json(tmp_path):
    path = tmp_path / "rules.json"
    path.write_text("{oops", encoding="utf-8")
    with pytest.raises(RuleConfigError, match="not valid JSON"):
        load_rules(path)


@pytest.mark.parametrize("content", [[], {"column": "a", "rule": "not_null"}])
def test_rules_file_must_be_a_non_empty_list(tmp_path, content):
    with pytest.raises(RuleConfigError, match="non-empty JSON list"):
        load_rules(write_rules(tmp_path, content))


@pytest.mark.parametrize(
    "spec",
    [
        {"column": "a"},
        {"rule": "not_null"},
        {"column": "", "rule": "not_null"},
        "not an object",
    ],
)
def test_malformed_rule_specs(spec):
    with pytest.raises(RuleConfigError):
        build_rule(spec)


def test_bad_rule_options(tmp_path):
    with pytest.raises(RuleConfigError, match="Invalid rule"):
        load_rules(write_rules(tmp_path, [{"column": "a", "rule": "range", "min": "abc"}]))

    with pytest.raises(RuleConfigError, match="Invalid rule"):
        load_rules(write_rules(tmp_path, [{"column": "a", "rule": "allowed_values"}]))