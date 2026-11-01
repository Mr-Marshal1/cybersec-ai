"""Читання та перевірка завантаженого CSV із мережевими потоками (без залежності від БД)."""
from __future__ import annotations

import io

import pandas as pd


class FlowFileError(ValueError):
    """Файл не можна прийняти: некоректний CSV, немає потрібних колонок, завеликий тощо."""


def parse_flows_csv(data: bytes, required_columns: list[str], max_rows: int) -> pd.DataFrame:
    if not data.strip():
        raise FlowFileError("Файл порожній")
    try:
        frame = pd.read_csv(io.BytesIO(data))
    except ValueError as exc:  # EmptyDataError, ParserError і UnicodeDecodeError є підкласами ValueError
        raise FlowFileError("Файл не є коректним CSV") from exc

    frame.columns = [str(column).strip().lower() for column in frame.columns]
    if frame.empty:
        raise FlowFileError("У файлі немає рядків з даними")
    if len(frame) > max_rows:
        raise FlowFileError(f"Забагато рядків: {len(frame)} (максимум {max_rows})")
    missing = [column for column in required_columns if column not in frame.columns]
    if missing:
        raise FlowFileError("У файлі немає обов'язкових колонок: " + ", ".join(missing))
    return frame.reset_index(drop=True)


def clean_value(value):
    """Значення, придатне для JSON: NaN → None, числа numpy → звичайні числа Python."""
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and value != value:
        return None
    return value


def clean_record(record: dict) -> dict:
    return {key: clean_value(value) for key, value in record.items()}
