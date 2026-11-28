"""End-to-end tests for the command-line interface."""

import json
import shutil

import pandas as pd
import pytest

import data_processor.cli as cli
from data_processor.cli import EXIT_ERROR, EXIT_OK, EXIT_VALIDATION_FAILED, main


# --- clean -------------------------------------------------------------------


def test_clean_prints_report_and_preview(users_csv, capsys):
    code = main(["clean", str(users_csv)])
    captured = capsys.readouterr()

    assert code == EXIT_OK
    assert "Cleaning report" in captured.out
    assert "David Lee" in captured.out
    assert captured.err == ""  # no log output at the default verbosity


def test_clean_saves_csv(users_csv, tmp_path, capsys):
    output = tmp_path / "clean.csv"
    code = main(["clean", str(users_csv), "-o", str(output)])

    assert code == EXIT_OK
    assert "Saved 6 rows" in capsys.readouterr().out
    assert pd.read_csv(output).shape == (6, 6)


def test_clean_saves_json(users_csv, tmp_path):
    output = tmp_path / "clean.json"
    assert main(["clean", str(users_csv), "-o", str(output)]) == EXIT_OK
    assert len(json.loads(output.read_text(encoding="utf-8"))) == 6


def test_clean_reads_json_input(users_json, capsys):
    assert main(["clean", str(users_json)]) == EXIT_OK
    assert "Cleaning report" in capsys.readouterr().out


# --- validate ----------------------------------------------------------------


def test_validate_reports_issues_and_exit_code(users_csv, rules_file, tmp_path, capsys):
    issues = tmp_path / "issues.csv"
    valid = tmp_path / "valid.csv"
    invalid = tmp_path / "invalid.csv"

    code = main([
        "validate", str(users_csv), "--rules", str(rules_file),
        "-o", str(issues),
        "--valid-output", str(valid),
        "--invalid-output", str(invalid),
    ])
    out = capsys.readouterr().out

    assert code == EXIT_VALIDATION_FAILED
    assert "Found 6 issues in 4 rows" in out
    assert pd.read_csv(issues).shape[0] == 6
    assert pd.read_csv(valid).shape == (2, 6)
    assert pd.read_csv(invalid).shape == (4, 6)


def test_validate_succeeds_on_valid_data(tmp_path, capsys):
    data = tmp_path / "good.csv"
    data.write_text("id,email,age\n1,a@b.com,30\n2,c@d.org,40\n", encoding="utf-8")
    rules = tmp_path / "rules.json"
    rules.write_text(
        json.dumps([
            {"column": "email", "rule": "email"},
            {"column": "age", "rule": "range", "min": 0, "max": 120},
        ]),
        encoding="utf-8",
    )

    assert main(["validate", str(data), "--rules", str(rules)]) == EXIT_OK
    assert "All rows are valid" in capsys.readouterr().out


def test_validate_requires_rules_option(users_csv):
    with pytest.raises(SystemExit) as exc_info:
        main(["validate", str(users_csv)])
    assert exc_info.value.code == 2


# --- stats, filter, aggregate ------------------------------------------------------


def test_stats(sales_csv, capsys):
    assert main(["stats", str(sales_csv), "--columns", "quantity"]) == EXIT_OK
    assert "quantity" in capsys.readouterr().out


def test_filter_and_sort(sales_csv, capsys):
    code = main([
        "filter", str(sales_csv),
        "--where", "unit_price>=100", "--sort", "unit_price", "--desc",
    ])

    assert code == EXIT_OK
    assert "Matched 4 of 10 rows" in capsys.readouterr().out


def test_filter_with_no_matches_warns(sales_csv, capsys):
    code = main(["filter", str(sales_csv), "--where", "quantity>100"])
    captured = capsys.readouterr()

    assert code == EXIT_OK
    assert "(no rows)" in captured.out
    assert "WARNING" in captured.err


def test_filter_needs_a_condition_or_sort(sales_csv, capsys):
    code = main(["filter", str(sales_csv)])

    assert code == EXIT_ERROR
    assert "Provide at least one --where" in capsys.readouterr().err


def test_aggregate(sales_csv, capsys):
    code = main([
        "aggregate", str(sales_csv),
        "--group-by", "region", "--metrics", "quantity:sum", "unit_price:mean",
    ])
    out = capsys.readouterr().out

    assert code == EXIT_OK
    assert "East" in out
    assert "157.5" in out
    assert "75.75" in out


# --- logging options ----------------------------------------------------------------


def test_verbose_shows_info_messages(users_csv, capsys):
    main(["clean", str(users_csv), "-v"])
    assert "INFO: Loaded 8 rows" in capsys.readouterr().err


def test_default_verbosity_hides_info_messages(users_csv, capsys):
    main(["clean", str(users_csv)])
    assert "INFO" not in capsys.readouterr().err


def test_log_file_is_written(sales_csv, tmp_path):
    log_file = tmp_path / "run.log"
    assert main(["clean", str(sales_csv), "--log-file", str(log_file)]) == EXIT_OK

    text = log_file.read_text(encoding="utf-8")
    assert "Running command 'clean'" in text
    assert "DEBUG" in text


# --- errors ------------------------------------------------------------------------


def test_missing_input_file(tmp_path, capsys):
    code = main(["clean", str(tmp_path / "nope.csv")])

    assert code == EXIT_ERROR
    assert "ERROR: File not found" in capsys.readouterr().err


def test_unknown_required_column(sales_csv, capsys):
    code = main(["clean", str(sales_csv), "--required", "ghost"])

    assert code == EXIT_ERROR
    assert "Columns not found" in capsys.readouterr().err


def test_refuses_to_overwrite_the_input_file(sales_csv, tmp_path, capsys):
    copy = tmp_path / "sales.csv"
    shutil.copy(sales_csv, copy)
    original = copy.read_text(encoding="utf-8")

    code = main(["clean", str(copy), "-o", str(copy)])

    assert code == EXIT_ERROR
    assert "must not point to an input file" in capsys.readouterr().err
    assert copy.read_text(encoding="utf-8") == original


def test_refuses_to_use_the_input_file_as_log_file(sales_csv, tmp_path, capsys):
    copy = tmp_path / "sales.csv"
    shutil.copy(sales_csv, copy)

    code = main(["clean", str(copy), "--log-file", str(copy)])

    assert code == EXIT_ERROR
    assert "--log-file must not point to an input file" in capsys.readouterr().err


def test_unsupported_output_format(sales_csv, tmp_path, capsys):
    code = main(["clean", str(sales_csv), "-o", str(tmp_path / "out.txt")])

    assert code == EXIT_ERROR
    assert "Unsupported output format" in capsys.readouterr().err


def test_unexpected_error_is_reported_without_traceback(sales_csv, monkeypatch, capsys):
    def boom(args):
        raise RuntimeError("simulated bug")

    monkeypatch.setattr(cli, "load_and_clean", boom)
    code = main(["clean", str(sales_csv)])
    err = capsys.readouterr().err

    assert code == EXIT_ERROR
    assert "Unexpected error (RuntimeError): simulated bug" in err
    assert "Traceback" not in err


def test_keyboard_interrupt(sales_csv, monkeypatch, capsys):
    def interrupt(args):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "load_and_clean", interrupt)

    assert main(["clean", str(sales_csv)]) == 130
    assert "Interrupted" in capsys.readouterr().err


# --- argparse behaviour ----------------------------------------------------------------


def test_no_command_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main([])
    assert exc_info.value.code == 2


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])

    assert exc_info.value.code == 0
    assert "0.1.0" in capsys.readouterr().out