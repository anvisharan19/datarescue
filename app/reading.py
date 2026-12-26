"""Reads CSV and Excel files into plain text cells, a row at a time."""

import csv
import io
import re
import zipfile
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

MAX_UNZIPPED = 300 * 1024 * 1024


class BadFile(ValueError):
    """The file can't be used; the message is safe to show the user."""


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime | date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))  # Excel stores 9876543210 as 9876543210.0
    return str(value).replace("\x00", "").strip()


def _csv_rows(path: Path) -> Iterator[list[str]]:
    data = path.read_bytes()
    try:
        text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", "replace")
    try:
        dialect = csv.Sniffer().sniff(text[:20_000], ",;\t|")
    except csv.Error:
        dialect = csv.excel
    try:
        for row in csv.reader(io.StringIO(text, newline=""), dialect):
            yield [_cell(v) for v in row]
    except csv.Error as e:
        raise BadFile(f"This CSV file is damaged: {e}") from e


def _excel_rows(path: Path) -> Iterator[list[str]]:
    try:
        with zipfile.ZipFile(path) as z:
            if sum(f.file_size for f in z.infolist()) > MAX_UNZIPPED:
                raise BadFile("This Excel file is too large once opened")
        book = load_workbook(path, read_only=True, data_only=True)
    except BadFile:
        raise
    except Exception as e:
        raise BadFile("This Excel file could not be opened") from e
    try:
        for row in book.worksheets[0].iter_rows(values_only=True):
            yield [_cell(v) for v in row]
    finally:
        book.close()


def read_rows(path: Path) -> Iterator[tuple[int, list[str]]]:
    """(row number as Excel shows it, cells), header first. Blank rows are dropped but still counted."""
    rows = _excel_rows(path) if path.suffix == ".xlsx" else _csv_rows(path)
    rows = ((n, r) for n, r in enumerate(rows, 1) if any(r))
    top, header = next(rows, (0, None))
    if not header:
        raise BadFile("This file is empty")
    seen, names = {}, []
    for n, h in enumerate(header, 1):
        name = re.sub(r"\s+", " ", h) or f"Column {n}"
        seen[name] = seen.get(name, 0) + 1
        names.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    yield top, names
    for n, r in rows:
        yield n, (r + [""] * len(names))[: len(names)]
