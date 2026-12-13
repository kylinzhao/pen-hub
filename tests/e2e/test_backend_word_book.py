"""Requirement 5, the backend's half: after ten lookups the backend shows the ten words
in time order, searches them, and exports them to CSV and Excel.

How the lookups leave the pen is checked in test_word_book.py. Here a browser
that has given the passphrase reads what arrived at the hub.
"""

import csv
import html
import io
import re
import urllib.parse
import zipfile
from datetime import datetime

import pytest
from openpyxl import load_workbook

from tests.browser import BEHIND_THE_DOOR, get, post_lookups, sign_in

WORDS = [
    ("apple", "n. 苹果"),
    ("tiger", "n. 老虎"),
    ("river", "n. 河流"),
    ("lamp", "n. 台灯"),
    ("cloud", "n. 云"),
    ("bread", "n. 面包"),
    ("chair", "n. 椅子"),
    ("dance", "v. 跳舞"),
    ("green", "adj. 绿色的"),
    ("house", "n. 房子"),
]
NEWEST_FIRST = [text for text, _ in reversed(WORDS)]
A_SCRIPT = "<script>window.alert('看了孩子的词本')</script>"


def lookup(identity: str, text: str, detail: str, second: int) -> dict:
    """A record as the pen's stock app reports it: scanned at 08:00 and `second` seconds."""
    return {
        "id": identity,
        "kind": "word",
        "text": text,
        "detail": detail,
        "looked_up_at": f"2026-12-13T08:00:{second:02d}+00:00",
        "source": "stock-app",
    }


TEN_LOOKUPS = [
    lookup(f"w{index:02d}", text, detail, index) for index, (text, detail) in enumerate(WORDS)
]


@pytest.fixture
async def signed_in(hub_factory):
    """The backend behind its passphrase, and a browser let in."""
    hub = await hub_factory(**BEHIND_THE_DOOR)
    return hub, await sign_in(hub)


def shown(iso_time: str) -> str:
    """An ISO time as the page or a file shows it: the hub's own zone. A page leaves
    the year out when it is this one."""
    local = datetime.fromisoformat(iso_time).astimezone()
    pattern = "%m-%d %H:%M" if local.year == datetime.now().year else "%Y-%m-%d %H:%M"
    return local.strftime(pattern)


def written(iso_time: str) -> str:
    """An ISO time as an export writes it: the hub's own zone, with its offset."""
    return datetime.fromisoformat(iso_time).astimezone().isoformat(timespec="seconds")


def table_on(page: str, columns: int) -> list[list[str]]:
    """The table on a page, row by row, each cell as the text a person reads."""
    cells = [
        html.unescape(re.sub(r"<[^>]+>", "", found))
        for found in re.findall(r"<td[^>]*>(.*?)</td>", page, flags=re.S)
    ]
    return [cells[at : at + columns] for at in range(0, len(cells), columns)]


def word_sheet() -> list[list[str]]:
    """The word book as a spreadsheet shows it: a header, then the ten words newest first."""
    return [
        ["text", "detail", "first_seen", "last_seen", "times"],
        *[
            [
                record["text"],
                record["detail"],
                written(record["looked_up_at"]),
                written(record["looked_up_at"]),
                1,
            ]
            for record in reversed(TEN_LOOKUPS)
        ],
    ]


async def test_ten_lookups_show_as_ten_words_newest_first(signed_in):
    hub, browser = signed_in
    await post_lookups(hub, TEN_LOOKUPS)

    answer = await get(browser, "/words")

    assert answer.status == 200
    assert [row[0] for row in table_on(answer.text, 4)] == NEWEST_FIRST, "newest first"
    assert table_on(answer.text, 4) == [
        [record["text"], record["detail"], shown(record["looked_up_at"]), "1"]
        for record in reversed(TEN_LOOKUPS)
    ]


async def test_a_word_scanned_again_shows_its_latest_time_and_how_many_times(signed_in):
    hub, browser = signed_in
    await post_lookups(
        hub,
        [
            lookup("a1", "apple", "n. 苹果", 0),
            lookup("a2", "apple", "n. 苹果", 30),
            lookup("a3", "Apple", "n. 苹果", 59),
        ],
    )

    page = await get(browser, "/words")

    assert table_on(page.text, 4) == [["Apple", "n. 苹果", shown("2026-12-13T08:00:59+00:00"), "3"]]


async def test_a_search_finds_a_word_by_its_text_or_its_meaning(signed_in):
    hub, browser = signed_in
    await post_lookups(hub, TEN_LOOKUPS)

    by_text = await get(browser, "/words?q=" + urllib.parse.quote("TIGER"))
    by_meaning = await get(browser, "/words?q=" + urllib.parse.quote("老虎"))
    nothing = await get(browser, "/words?q=zzz")

    assert [row[0] for row in table_on(by_text.text, 4)] == ["tiger"]
    assert 'value="TIGER"' in by_text.text, "the search box keeps what was looked for"
    assert [row[0] for row in table_on(by_meaning.text, 4)] == ["tiger"]
    assert table_on(nothing.text, 4) == []
    assert "没有找到" in nothing.text


async def test_with_nothing_looked_up_the_page_says_so(signed_in):
    _, browser = signed_in

    page = await get(browser, "/words")

    assert page.status == 200
    assert "还没有" in page.text


@pytest.mark.parametrize("window", ["offset=-5", "offset=soon", "offset=500"])
async def test_a_window_that_makes_no_sense_shows_words_from_the_start(signed_in, window):
    hub, browser = signed_in
    await post_lookups(hub, TEN_LOOKUPS)

    page = await get(browser, f"/words?{window}")

    assert page.status == 200
    assert [row[0] for row in table_on(page.text, 4)] == NEWEST_FIRST


async def test_fifty_words_fill_a_page_and_the_rest_are_one_link_away(signed_in):
    hub, browser = signed_in
    many = [lookup(f"m{index:03d}", f"word{index:03d}", "", index) for index in range(55)]
    await post_lookups(hub, many)

    first = await get(browser, "/words")
    rest = await get(browser, "/words?offset=50")

    assert len(table_on(first.text, 4)) == 50
    assert 'href="/words?offset=50"' in first.text, "the way to the older words"
    assert [row[0] for row in table_on(rest.text, 4)] == [
        f"word{index:03d}" for index in range(4, -1, -1)
    ]
    assert 'href="/words">较新的' in rest.text, "and the way back to the newest ones"


async def test_a_word_or_meaning_with_markup_in_it_is_shown_as_text(signed_in):
    hub, browser = signed_in
    await post_lookups(hub, [lookup("x1", A_SCRIPT, "<b>bold</b> & more", 0)])

    page = await get(browser, "/words?q=" + urllib.parse.quote("<script>"))

    assert page.status == 200
    assert "<script>" not in page.text and "<b>" not in page.text
    when = "2026-12-13T08:00:00+00:00"
    assert table_on(page.text, 4) == [[A_SCRIPT, "<b>bold</b> & more", shown(when), "1"]]
    assert 'value="&lt;script&gt;"' in page.text, "the search box shows what was looked for"


async def test_the_word_book_downloads_as_csv_and_excel(signed_in):
    hub, browser = signed_in
    await post_lookups(hub, TEN_LOOKUPS)
    page = await get(browser, "/words")

    assert 'href="/api/words/export.csv"' in page.text
    assert 'href="/api/words/export.xlsx"' in page.text

    csv_file = await get(browser, "/api/words/export.csv")
    xlsx_file = await get(browser, "/api/words/export.xlsx")

    assert csv_file.status == xlsx_file.status == 200
    assert csv_file.body.startswith(b"\xef\xbb\xbf"), "the byte-order mark Excel needs"
    opened = csv.reader(io.StringIO(csv_file.body.decode("utf-8-sig")))
    assert list(opened) == [[str(cell) for cell in row] for row in word_sheet()], (
        "a CSV is all text"
    )
    assert zipfile.is_zipfile(io.BytesIO(xlsx_file.body))
    with zipfile.ZipFile(io.BytesIO(xlsx_file.body)) as book:
        sheets = [name for name in book.namelist() if name.startswith("xl/worksheets/sheet")]
        assert sheets == ["xl/worksheets/sheet1.xml"]
    assert [
        list(row) for row in load_workbook(io.BytesIO(xlsx_file.body)).active.values
    ] == word_sheet()


async def test_a_download_is_the_whole_search(signed_in):
    hub, browser = signed_in
    await post_lookups(hub, TEN_LOOKUPS)

    page = await get(browser, "/words?q=tiger")
    csv_file = await get(browser, "/api/words/export.csv?q=tiger")

    assert 'href="/api/words/export.csv?q=tiger"' in page.text
    opened = list(csv.reader(io.StringIO(csv_file.body.decode("utf-8-sig"))))
    assert [row[0] for row in opened] == ["text", "tiger"]
