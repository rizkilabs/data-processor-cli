"""Build validation rules from a JSON rules file."""

from __future__ import annotations

logger = logging.getLogger(__name__)
import json
from pathlib import Path

from data_processor.exceptions import RuleConfigError
logger = logging.getLogger(__name__)
from data_processor.validator import (
    Rule,
    allowed_values,
    date_range,
    email_format,
    not_null,
    numeric_range,
    unique,
)

SUPPORTED_RULES = ["allowed_values", "date_range", "email", "not_null", "range", "unique"]


def build_rule(spec: dict) -> Rule:
    """Create a Rule from one JSON object such as {"column": "age", "rule": "range", "min": 0}."""
    if not isinstance(spec, dict):
        raise RuleConfigError(f"Each rule must be a JSON object, got: {spec!r}")

    column = spec.get("column")
    kind = spec.get("rule")
    if not isinstance(column, str) or not column or not isinstance(kind, str):
        raise RuleConfigError(f"Each rule needs 'column' and 'rule' keys: {spec!r}")

    try:
        if kind == "not_null":
            return not_null(column)
        if kind == "unique":
            return unique(column)
        if kind == "email":
            return email_format(column)
        if kind == "range":
            return numeric_range(column, spec.get("min"), spec.get("max"))
        if kind == "date_range":
            return date_range(column, spec.get("min"), spec.get("max"))
        if kind == "allowed_values":
            return allowed_values(column, spec.get("values"))
    except (TypeError, ValueError) as exc:
        raise RuleConfigError(f"Invalid rule {spec!r}: {exc}") from exc

    raise RuleConfigError(
        f"Unknown rule type '{kind}'. Supported types: {', '.join(SUPPORTED_RULES)}"
    )


def load_rules(path) -> list[Rule]:
    """Load and build all rules from a JSON file."""
    file_path = Path(path)
    if not file_path.is_file():
        raise RuleConfigError(f"Rules file not found: {file_path}")

    try:
        with file_path.open(encoding="utf-8") as handle:
            specs = json.load(handle)
    except OSError as exc:
        raise RuleConfigError(f"Cannot read rules file {file_path}: {exc}") from exc
    except ValueError as exc:  # covers invalid JSON and bad text encoding
        raise RuleConfigError(f"Rules file is not valid JSON: {exc}") from exc

    if not isinstance(specs, list) or not specs:
        raise RuleConfigError("Rules file must contain a non-empty JSON list of rules")

    rules = [build_rule(spec) for spec in specs]
    logger.info("Loaded %d rules from %s", len(rules), file_path)
    return rules