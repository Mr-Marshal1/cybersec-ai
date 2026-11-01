"""Тести читання й перевірки завантажених CSV із потоками."""
import numpy as np
import pytest

from app.services.flows_csv import FlowFileError, clean_record, clean_value, parse_flows_csv

COLUMNS = ["dur", "sbytes"]


def test_valid_csv_is_parsed_and_columns_normalized():
    frame = parse_flows_csv(b" DUR , SBytes ,extra\n1.5,100,x\n2.5,200,y\n", COLUMNS, max_rows=10)
    assert list(frame.columns) == ["dur", "sbytes", "extra"]
    assert len(frame) == 2


@pytest.mark.parametrize("data", [b"", b"   \n  ", b"dur,sbytes\n"])
def test_empty_files_are_rejected(data):
    with pytest.raises(FlowFileError):
        parse_flows_csv(data, COLUMNS, max_rows=10)


def test_missing_required_columns_are_listed():
    with pytest.raises(FlowFileError) as error:
        parse_flows_csv(b"dur\n1.0\n", COLUMNS, max_rows=10)
    assert "sbytes" in str(error.value)


def test_binary_garbage_is_rejected():
    with pytest.raises(FlowFileError):
        parse_flows_csv(bytes(range(256)) * 4, COLUMNS, max_rows=10)


def test_row_limit_is_enforced():
    data = b"dur,sbytes\n" + b"1,2\n" * 11
    with pytest.raises(FlowFileError) as error:
        parse_flows_csv(data, COLUMNS, max_rows=10)
    assert "максимум 10" in str(error.value)


def test_clean_value_makes_values_json_safe():
    assert clean_value(float("nan")) is None
    assert clean_value(np.nan) is None
    assert clean_value(np.int64(5)) == 5 and type(clean_value(np.int64(5))) is int
    assert clean_value(np.float64(1.5)) == 1.5 and type(clean_value(np.float64(1.5))) is float
    assert clean_value("tcp") == "tcp"


def test_clean_record_replaces_nan():
    assert clean_record({"a": float("nan"), "b": 1, "c": "x"}) == {"a": None, "b": 1, "c": "x"}
