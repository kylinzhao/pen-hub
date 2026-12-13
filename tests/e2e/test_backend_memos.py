"""Requirement 6, the backend's half: three things said on the pen are on the
backend, newest first, and they export.

The pen's half, holding VOL+ and the words being kept, is checked in test_memo.py.
"""

import asyncio
import csv
import io
import json
import urllib.parse
import zipfile
from collections.abc import AsyncIterator

import pytest
from openpyxl import load_workbook

from pen_hub.contracts import wand
from sim.fake_asr import wav_for
from sim.pen_sim import PenSim
from tests.browser import (
    BEHIND_THE_DOOR,
    TOKEN,
    download,
    get,
    shown,
    sign_in,
    table_on,
    written,
)
from tests.http import call

SAID = ["明天带红领巾", "周五交科学作业", "给奶奶打电话"]
A_SCRIPT = '<script>window.alert("看了速记")</script>'


async def said_on_the_pen(hub, text: str) -> dict:
    """A memo filed the way a program files it, with the token. The pen's VOL+ leaves
    the same line."""
    status, body = await asyncio.to_thread(
        call,
        f"{hub.http_url}/api/memos",
        {"text": text},
        {"Authorization": f"Bearer {TOKEN}"},
    )
    assert status == 201
    return json.loads(body)


async def memos_of(hub) -> list[dict]:
    _, body = await asyncio.to_thread(
        call, f"{hub.http_url}/api/memos", None, {"Authorization": f"Bearer {TOKEN}"}
    )
    return json.loads(body)["memos"]


async def say(pen: PenSim, text: str) -> str:
    """Hold VOL+ on the pen and say `text`. Answers what the pen said out loud."""
    await pen.say(wav_for(text), mode="code_input")
    spoken = await pen.wait_for(lambda message: isinstance(message, wand.TtsSpeak))
    return spoken.text


async def export(hub, kind: str, query: str = "") -> tuple[int, str | None, str | None, bytes]:
    return await asyncio.to_thread(download, f"{hub.http_url}/api/memos/export.{kind}{query}")


def sheet_of(memos: list[dict]) -> list[list[str]]:
    """The export as a spreadsheet shows it: a header, then the memos newest first."""
    return [
        ["created_at", "text"],
        *[[written(memo["created_at"]), memo["text"]] for memo in reversed(memos)],
    ]


@pytest.fixture
async def signed_in(hub_factory) -> AsyncIterator[tuple]:
    """The backend behind its passphrase, a browser let in, and the pen connected."""
    hub = await hub_factory(**BEHIND_THE_DOOR)
    pen = PenSim()
    target = await pen.discover(port=hub.discovery_port)
    assert target is not None, "the hub did not answer discovery"
    await pen.connect(*target)
    yield hub, await sign_in(hub), pen
    await pen.close()


async def test_three_things_said_on_the_pen_are_on_the_backend_newest_first(signed_in):
    hub, browser, pen = signed_in
    answered = [await say(pen, text) for text in reversed(SAID)]
    assert answered == [f"记下了：{text}" for text in reversed(SAID)]

    page = await get(browser, "/memos")

    assert page.status == 200
    kept = await memos_of(hub)
    assert [memo["text"] for memo in kept] == SAID, "the newest first"
    assert table_on(page.text, 2) == [[shown(memo["created_at"]), memo["text"]] for memo in kept]


async def test_a_memo_with_markup_in_it_is_shown_as_text(signed_in):
    hub, browser, _ = signed_in
    memo = await said_on_the_pen(hub, f"{A_SCRIPT} & <b>more</b>")

    page = await get(browser, "/memos")

    assert page.status == 200
    assert "<script>" not in page.text and "<b>" not in page.text
    assert table_on(page.text, 2) == [[shown(memo["created_at"]), memo["text"]]]


async def test_with_no_memos_the_page_says_so(signed_in):
    _, browser, _ = signed_in

    page = await get(browser, "/memos")

    assert page.status == 200
    assert "还没有" in page.text


async def test_fifty_memos_fill_a_page_and_the_rest_are_one_link_away(signed_in):
    hub, browser, _ = signed_in
    for index in range(55):
        await said_on_the_pen(hub, f"第{index}条")

    first = await get(browser, "/memos")
    rest = await get(browser, "/memos?offset=50")

    assert [row[1] for row in table_on(first.text, 2)] == [
        f"第{index}条" for index in range(54, 4, -1)
    ]
    assert 'href="/memos?offset=50"' in first.text
    assert [row[1] for row in table_on(rest.text, 2)] == [
        f"第{index}条" for index in range(4, -1, -1)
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
    assert opened == [["created_at", "text"], [written(wanted["created_at"]), wanted["text"]]]


async def test_the_memos_page_downloads_what_the_pen_said(signed_in):
    hub, browser, pen = signed_in
    for text in SAID:
        await say(pen, text)

    page = await get(browser, "/memos")
    csv_file = await get(browser, "/api/memos/export.csv")
    xlsx_file = await get(browser, "/api/memos/export.xlsx")

    assert 'href="/api/memos/export.csv"' in page.text
    assert 'href="/api/memos/export.xlsx"' in page.text
    assert csv_file.status == xlsx_file.status == 200
    said_oldest_first = list(reversed(await memos_of(hub)))
    opened = csv.reader(io.StringIO(csv_file.body.decode("utf-8-sig")))
    assert list(opened) == sheet_of(said_oldest_first)
    book = load_workbook(io.BytesIO(xlsx_file.body))
    assert [list(row) for row in book.active.values] == sheet_of(said_oldest_first)
