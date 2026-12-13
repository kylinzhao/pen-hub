"""Requirement 6, the backend's half: the voice memos are on the backend, and they export.

The pen's half, holding VOL+ and the words being kept, is checked in test_memo.py.
"""

import asyncio
import csv
import io
import json
import urllib.parse
import zipfile
from datetime import datetime

from openpyxl import load_workbook

from tests.browser import download
from tests.http import call

SAID = ["明天带红领巾", "周五交科学作业", "给奶奶打电话"]


async def said_on_the_pen(hub, text: str) -> dict:
    """A memo as the pen's VOL+ leaves it. The program's door files it the same way."""
    status, body = await asyncio.to_thread(call, f"{hub.http_url}/api/memos", {"text": text})
    assert status == 201
    return json.loads(body)


async def export(hub, kind: str, query: str = "") -> tuple[int, str | None, str | None, bytes]:
    return await asyncio.to_thread(download, f"{hub.http_url}/api/memos/export.{kind}{query}")


def wall_clock(iso_time: str) -> str:
    """An ISO time from the API as the clock on the wall in this zone shows it."""
    return datetime.fromisoformat(iso_time).astimezone().isoformat(timespec="seconds")


def sheet_of(memos: list[dict]) -> list[list[str]]:
    """The export as a spreadsheet shows it: a header, then the memos newest first."""
    return [
        ["created_at", "text"],
        *[[wall_clock(memo["created_at"]), memo["text"]] for memo in reversed(memos)],
    ]


async def test_three_memos_export_to_csv_with_the_chinese_intact(hub):
    memos = [await said_on_the_pen(hub, text) for text in SAID]

    status, content_type, disposition, body = await export(hub, "csv")

    assert status == 200
    assert content_type == "text/csv; charset=utf-8"
    assert disposition == 'attachment; filename="memos.csv"'
    assert body.startswith(b"\xef\xbb\xbf"), "the byte-order mark Excel needs to read UTF-8"
    opened = csv.reader(io.StringIO(body.decode("utf-8-sig")))
    assert list(opened) == sheet_of(memos)


async def test_three_memos_export_to_excel_in_one_sheet(hub):
    memos = [await said_on_the_pen(hub, text) for text in SAID]

    status, content_type, disposition, body = await export(hub, "xlsx")

    assert status == 200
    assert content_type == ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert disposition == 'attachment; filename="memos.xlsx"'
    assert zipfile.is_zipfile(io.BytesIO(body))
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        assert "xl/workbook.xml" in book.namelist()
        sheets = [name for name in book.namelist() if name.startswith("xl/worksheets/sheet")]
        assert sheets == ["xl/worksheets/sheet1.xml"]
    assert [list(row) for row in load_workbook(io.BytesIO(body)).active.values] == sheet_of(memos)


async def test_an_export_with_no_memos_is_a_header_and_nothing_under_it(hub):
    _, _, _, body = await export(hub, "csv")
    assert list(csv.reader(io.StringIO(body.decode("utf-8-sig")))) == [["created_at", "text"]]

    _, _, _, body = await export(hub, "xlsx")
    assert [list(row) for row in load_workbook(io.BytesIO(body)).active.values] == [
        ["created_at", "text"]
    ]


async def test_an_export_honours_a_search(hub):
    await said_on_the_pen(hub, SAID[0])
    wanted = await said_on_the_pen(hub, SAID[1])

    _, _, _, body = await export(hub, "csv", "?q=" + urllib.parse.quote("作业"))

    opened = list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))
    assert opened == [["created_at", "text"], [wall_clock(wanted["created_at"]), wanted["text"]]]
