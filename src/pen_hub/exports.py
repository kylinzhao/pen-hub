"""The word book, the history, the memos, the word books of 听写 and its marks
as files: CSV, and Excel through openpyxl.

Each carries every row of one search, in the order the list shows them. A
time is written in the hub's own zone with its offset, because the person
who opens the file reads it off the clock on the wall.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Sequence
from datetime import datetime

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

CSV_TYPE = "text/csv; charset=utf-8"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# A column of an export: its header, and what it writes for one row.
Column = tuple[str, Callable[[object], object]]

WORD_COLUMNS: tuple[Column, ...] = (
    ("text", lambda word: word.text),
    ("detail", lambda word: word.detail),
    ("first_seen", lambda word: _wall_clock(word.first_seen)),
    ("last_seen", lambda word: _wall_clock(word.last_seen)),
    ("times", lambda word: word.times),
)

LOOKUP_COLUMNS: tuple[Column, ...] = (
    ("looked_up_at", lambda lookup: _wall_clock(lookup.looked_up_at)),
    ("kind", lambda lookup: lookup.kind),
    ("text", lambda lookup: lookup.text),
    ("detail", lambda lookup: lookup.detail),
    ("source", lambda lookup: lookup.source),
)

MEMO_COLUMNS: tuple[Column, ...] = (
    ("created_at", lambda memo: _wall_clock(memo.created_at)),
    ("text", lambda memo: memo.text),
)

# One row a word book: the list the backend's 词书 page shows.
WORDBOOK_COLUMNS: tuple[Column, ...] = (
    ("name", lambda book: book.name),
    ("words", lambda book: len(book.entries)),
    ("updated", lambda book: _wall_clock(book.updated)),
)

# One row a mark of a 听写 round, in the order of the pen's own line.
MARK_COLUMNS: tuple[Column, ...] = (
    ("at", lambda mark: _wall_clock(mark.at)),
    ("source", lambda mark: mark.source),
    ("scope", lambda mark: mark.scope),
    ("mode", lambda mark: mark.mode),
    ("gap", lambda mark: mark.gap),
    ("round", lambda mark: mark.round),
    ("of", lambda mark: mark.of),
    ("hint", lambda mark: mark.hint),
    ("text", lambda mark: mark.text),
    ("ok", lambda mark: mark.ok),
)


def csv_file(columns: Sequence[Column], rows: Sequence[object]) -> tuple[bytes, str]:
    """The rows as CSV, and the content type to send it with."""
    out = io.StringIO()
    csv.writer(out).writerows([[_plain(cell) for cell in row] for row in _table(columns, rows)])
    # Excel on Windows reads a CSV that has no byte-order mark as the system's
    # code page, and the Chinese in it comes out garbled.
    return out.getvalue().encode("utf-8-sig"), CSV_TYPE


def xlsx_file(columns: Sequence[Column], rows: Sequence[object]) -> tuple[bytes, str]:
    """The rows as an Excel workbook, and the content type to send it with."""
    workbook = Workbook()
    sheet = workbook.active
    table = _table(columns, rows)
    for row in table:
        sheet.append(row)
    # A text that begins with "=" is written by openpyxl as a formula; it is
    # put back as the text it is.
    for cells in sheet.iter_rows(min_row=2):
        for cell in cells:
            if isinstance(cell.value, str) and cell.value.startswith("="):
                cell.data_type = "s"
    sheet.freeze_panes = "A2"
    # Excel cuts a cell off at the edge of its column.
    for index, column in enumerate(zip(*table, strict=True), start=1):
        sheet.column_dimensions[get_column_letter(index)].width = min(
            max(_width(cell) for cell in column) + 2, 60
        )
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue(), XLSX_TYPE


def _table(columns: Sequence[Column], rows: Sequence[object]) -> list[list[object]]:
    return [[name for name, _ in columns], *[[cell(row) for _, cell in columns] for row in rows]]


# What a spreadsheet reads as the start of a formula (OWASP, CSV Injection).
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _plain(cell: object) -> object:
    """A text of the CSV that a spreadsheet would run as a formula, with a quote
    put before it: the spreadsheet then shows the text and runs nothing."""
    if isinstance(cell, str) and cell.lstrip(" ").startswith(_FORMULA):
        return "'" + cell
    return cell


def _wall_clock(moment: datetime) -> str:
    return moment.astimezone().isoformat(timespec="seconds")


def _width(value: object) -> int:
    # A Chinese character is as wide as two Latin ones.
    return sum(2 if ord(character) > 0x2E7F else 1 for character in str(value))
