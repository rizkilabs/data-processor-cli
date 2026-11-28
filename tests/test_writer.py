"""Tests for writing CSV and JSON files."""

import json

import numpy as np
import pandas as pd
import pytest

from data_processor.exceptions import DataWriteError
from data_processor.writer import write_dataset


def test_writes_csv(tmp_path):
    path = tmp_path / "out.csv"
    write_dataset(pd.DataFrame({"a": [1, 2], "b": ["x", "y"]}), path)

    result = pd.read_csv(path)
    assert result.shape == (2, 2)
    assert list(result["b"]) == ["x", "y"]


def test_writes_json_records_with_null(tmp_path):
    path = tmp_path / "out.json"
    write_dataset(pd.DataFrame({"a": [1.0, np.nan]}), path)

    assert json.loads(path.read_text(encoding="utf-8")) == [{"a": 1.0}, {"a": None}]


def test_dates_are_written_without_time(tmp_path):
    path = tmp_path / "out.csv"
    df = pd.DataFrame({"id": [1, 2], "d": pd.to_datetime(["2023-01-15", None])})
    write_dataset(df, path)

    text = path.read_text(encoding="utf-8")
    assert "2023-01-15" in text
    assert "00:00:00" not in text


def test_creates_missing_folders(tmp_path):
    path = tmp_path / "a" / "b" / "out.csv"
    write_dataset(pd.DataFrame({"a": [1]}), path)
    assert path.is_file()


def test_unsupported_format(tmp_path):
    with pytest.raises(DataWriteError, match="Unsupported output format"):
        write_dataset(pd.DataFrame({"a": [1]}), tmp_path / "out.txt")


def test_unwritable_location(tmp_path):
    blocker = tmp_path / "file.txt"
    blocker.write_text("x", encoding="utf-8")
    # A file cannot act as a parent folder
    with pytest.raises(DataWriteError, match="Cannot write"):
        write_dataset(pd.DataFrame({"a": [1]}), blocker / "out.csv")