"""Tests for reading CSV and JSON files."""

import pytest

from data_processor.exceptions import DataLoadError
from data_processor.reader import read_dataset


def test_reads_csv(users_csv):
    df = read_dataset(users_csv)
    assert df.shape == (8, 6)
    assert "email" in df.columns


def test_reads_json(users_json):
    df = read_dataset(users_json)
    assert df.shape == (5, 6)
    assert "email" in df.columns


def test_accepts_string_path(users_csv):
    assert len(read_dataset(str(users_csv))) == 8


def test_extension_is_case_insensitive(tmp_path):
    path = tmp_path / "DATA.CSV"
    path.write_text("a,b\n1,2\n", encoding="utf-8")
    assert read_dataset(path).shape == (1, 2)


def test_missing_file(tmp_path):
    with pytest.raises(DataLoadError, match="File not found"):
        read_dataset(tmp_path / "nope.csv")


def test_unsupported_extension(tmp_path):
    path = tmp_path / "data.txt"
    path.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(DataLoadError, match="Unsupported file format"):
        read_dataset(path)


def test_empty_file(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_bytes(b"")
    with pytest.raises(DataLoadError, match="File is empty"):
        read_dataset(path)


def test_header_only_csv(tmp_path):
    path = tmp_path / "header.csv"
    path.write_text("a,b\n", encoding="utf-8")
    with pytest.raises(DataLoadError, match="No data rows"):
        read_dataset(path)


def test_empty_json_list(tmp_path):
    path = tmp_path / "empty.json"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(DataLoadError, match="No data rows"):
        read_dataset(path)


def test_invalid_json(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(DataLoadError, match="Malformed content"):
        read_dataset(path)


def test_bad_encoding_is_reported_as_encoding_error(tmp_path):
    # Regression test: UnicodeDecodeError used to be reported as "Malformed content"
    path = tmp_path / "bad.csv"
    path.write_bytes(b"id,name\n1,\xff\xfe\n")
    with pytest.raises(DataLoadError, match="Cannot decode"):
        read_dataset(path)