"""The backend's 词书 and 听写 pages: behind the passphrase, what each shows, and
what a parent does there (docs/research/dictation.md sections 4.2 and 4.3).

Every check goes through HTTP against the hub, the way a browser does. The hub
here has no fallback configured, so no brain is ever asked.
"""

import asyncio
import csv
import html
import io
import json
import re
import zipfile
from datetime import datetime
from types import SimpleNamespace

import pytest

from pen_hub.app import Hub
from pen_hub.config import Settings
from pen_hub.wordbooks import Entry, WordBook
from sim.fake_asr import FakeASR
from tests.browser import (
    BEHIND_THE_DOOR,
    PASSPHRASE,
    TOKEN,
    Browser,
    get,
    post,
    shown,
    sign_in,
    table_on,
    written,
)
from tests.http import call

PAGES = ("/words", "/history", "/memos", "/readaloud", "/status", "/wordbooks", "/dictation")
A_BOOK = "wb-0123456789ab"
AT = "2026-12-16T13:41:12+00:00"
SESSION = "20261216T214005-431-a7f3"


def settings_for(tmp_path, **more: object) -> Settings:
    paths = {
        "wordbooks_path": str(tmp_path / "wordbooks.jsonl"),
        "dictation_path": str(tmp_path / "dictation.jsonl"),
    }
    return Settings(**{**paths, **more})


async def a_hub(settings: Settings) -> Hub:
    hub = Hub(settings, asr=FakeASR(), agent=None)
    await hub._http.start("127.0.0.1", 0)
    return hub


@pytest.fixture
async def locked(tmp_path):
    """The backend behind its passphrase, and a token for the pen."""
    hub = await a_hub(settings_for(tmp_path, **BEHIND_THE_DOOR))
    yield hub
    await hub._http.stop()


@pytest.fixture
async def backend(locked):
    browser = await sign_in(locked)
    yield SimpleNamespace(hub=locked, browser=browser)


def said_on(page: str) -> str:
    """What a page says, one line a run of text, as tests/e2e/test_backend_door.py reads it."""
    body = page.partition("<body>")[2]
    return "\n".join(found.strip() for found in re.findall(r">([^<]*)<", body) if found.strip())


def box_on(page: str) -> str:
    found = re.search(r"<textarea[^>]*>(.*?)</textarea>", page, flags=re.S)
    return html.unescape(found.group(1)) if found else ""


def rows_on(page: str) -> list[tuple[str, str, str]]:
    """The check page's rows: the word, the meaning in its input, and what is said beside it."""
    return [
        (html.unescape(word), html.unescape(meaning), note.strip())
        for word, meaning, note in re.findall(
            r'<td class="word">(.*?)</td><td><input name="m_\d+" value="(.*?)" maxlength="30"'
            r'[^>]*></td><td class="mark">(.*?)</td>',
            page,
        )
    ]


def tables_on(page: str) -> list[str]:
    """The tables of a page, one string each, in the order it shows them."""
    return re.findall(r"<table.*?</table>", page, flags=re.S)


def a_book(*words: tuple[str, str]) -> WordBook:
    return WordBook(
        id=A_BOOK,
        name="四年级上",
        updated=datetime.fromisoformat(AT),
        entries=tuple(Entry(text=text, hint=hint) for text, hint in words),
    )


def word(number: int) -> str:
    """A word of letters only, another one for each number under 17576."""
    return "word" + "".join(chr(97 + number // 26**k % 26) for k in (2, 1, 0))


async def marks(hub, *lines: dict) -> None:
    """Post marks the way the pen's sync does: in one batch, with the token."""
    status, body = await asyncio.to_thread(
        call,
        f"{hub.http_url}/api/pen/dictation/results",
        {"marks": lines},
        {"Authorization": f"Bearer {TOKEN}"},
    )
    assert (status, json.loads(body)["rejected"]) == (200, []), "every mark was taken"


def line(session: str, **changes: object) -> dict:
    """A mark as the pen writes it: the first word of a round of ten, marked right."""
    mark = {
        "id": f"{session}-1-1",
        "at": "2026-12-16T21:41:12",
        "source": "words",
        "scope": "today",
        "mode": "zh",
        "gap": 10,
        "round": 1,
        "of": 10,
        "hint": False,
        "text": "elephant",
        "ok": True,
    }
    return {**mark, **changes}


# Behind the passphrase.


async def test_signed_out_the_two_pages_and_their_posts_lead_back_to_the_login(locked):
    browser = Browser(locked.http_url)

    for path in ("/wordbooks", "/dictation"):
        answer = await get(browser, path)
        assert (answer.status, answer.location) == (303, f"/?next={path}"), path
    assert (await post(browser, "/wordbooks/preview", name="一", text="apple")).location == "/"
    assert (await post(browser, "/wordbooks/delete", id=A_BOOK)).location == "/"
    assert (await get(browser, "/api/dictation/export.csv")).location == "/", "an export too"


async def test_with_no_passphrase_configured_the_pages_are_refused_in_one_line(tmp_path):
    hub = await a_hub(settings_for(tmp_path))
    browser = Browser(hub.http_url)
    try:
        for path in PAGES[-2:]:
            answer = await get(browser, path)

            assert answer.status == 503, path
            assert "PEN_HUB_OWNER_PASSWORD_HASH" in said_on(answer.text) and "口令" in said_on(
                answer.text
            )
            assert "\n" not in said_on(answer.text), "one line, and no page around it"
    finally:
        await hub._http.stop()


async def test_a_login_sends_back_to_the_page_it_came_from(locked):
    browser = Browser(locked.http_url)
    assert (await get(browser, "/dictation")).location == "/?next=/dictation"

    answer = await post(browser, "/login", passphrase=PASSPHRASE, **{"next": "/dictation"})

    assert answer.location == "/dictation"
    assert (await get(browser, "/dictation")).status == 200


async def test_the_nav_has_word_books_and_dictation_on_every_page(backend):
    for path in PAGES:
        page = await get(backend.browser, path)

        assert page.status == 200, path
        assert _nav_link("/wordbooks", "词书", path) in page.text, path
        assert _nav_link("/dictation", "听写", path) in page.text, path

    page = await get(backend.browser, "/wordbooks")
    assert '<a href="/wordbooks" aria-current="page">词书</a>' in page.text, "the page names itself"


def _nav_link(path: str, name: str, shown: str) -> str:
    """The nav's link to a page: marked as the one on show when it is that one."""
    marked = ' aria-current="page"' if path == shown else ""
    return f'<a href="{path}"{marked}>{name}</a>'


# The 词书 page.


async def test_with_no_word_books_the_page_says_so_and_offers_the_box(backend):
    page = await get(backend.browser, "/wordbooks")

    assert page.status == 200
    assert "还没有词书" in page.text
    assert tables_on(page.text) == []
    assert '<form method="post" action="/wordbooks/preview"' in page.text
    assert 'name="name"' in page.text and 'name="text"' in page.text
    assert 'href="/api/wordbooks/export.csv"' in page.text
    assert 'href="/api/wordbooks/export.xlsx"' in page.text


async def test_a_word_book_is_listed_with_its_words_and_its_way_out(backend):
    await backend.hub._wordbooks.put(a_book(("apple", "苹果")))

    page = await get(backend.browser, "/wordbooks")

    assert table_on(page.text, 4) == [["四年级上", "1", shown(AT), "删除"]]
    assert (
        f'<form method="post" action="/wordbooks/delete">'
        f'<input type="hidden" name="id" value="{A_BOOK}">'
    ) in page.text


async def test_deleting_takes_a_second_tap(backend):
    await backend.hub._wordbooks.put(a_book(("apple", ""), ("pear", "")))

    asked = await post(backend.browser, "/wordbooks/delete", id=A_BOOK)

    assert asked.status == 200
    assert "要删除《四年级上》吗" in asked.text and "里面有 2 个词" in asked.text
    assert 'name="confirm" value="yes"' in asked.text
    assert '<a href="/wordbooks">不删了，回去</a>' in asked.text
    assert await backend.hub._wordbooks.get(A_BOOK) is not None, "the first tap deletes nothing"

    deleted = await post(backend.browser, "/wordbooks/delete", id=A_BOOK, confirm="yes")

    assert (deleted.status, deleted.location) == (303, "/wordbooks?result=deleted")
    assert await backend.hub._wordbooks.get(A_BOOK) is None
    assert "词书已经删除" in (await get(backend.browser, "/wordbooks?result=deleted")).text
    again = await post(backend.browser, "/wordbooks/delete", id=A_BOOK, confirm="yes")
    assert again.location == "/wordbooks?result=no-book"


# The box that cannot start a draft.


@pytest.mark.parametrize(
    "name, text, said, kept",
    [
        ("", "apple", "请填词书的名字", "apple"),
        ("名" * 41, "apple", "词书名太长了", "apple"),
        ("一", "2026 年\n苹果 apple", "一个词也没有", "2026 年\n苹果 apple"),
    ],
    ids=["no-name", "a-long-name", "nothing-understood"],
)
async def test_a_box_that_cannot_start_a_draft_comes_back_with_the_reason(
    backend, name, text, said, kept
):
    answer = await post(backend.browser, "/wordbooks/preview", name=name, text=text)

    assert answer.status == 200
    assert 'name="id"' not in answer.text, "there is no check page"
    assert said in answer.text
    assert box_on(answer.text) == kept, "what was typed is not lost"
    assert f'value="{name}"' in answer.text


async def test_the_lines_that_were_not_understood_are_named(backend):
    answer = await post(
        backend.browser, "/wordbooks/preview", name="一", text="2026 年\n苹果 apple\napple."
    )

    assert "第 1 行「2026 年」没有看懂" in answer.text
    assert "第 2 行「苹果 apple」没有看懂" in answer.text
    assert "第 3 行「apple.」没有看懂" in answer.text


async def test_a_box_over_sixty_four_kilobytes_is_refused_and_not_shown_again(backend):
    answer = await post(backend.browser, "/wordbooks/preview", name="一", text="apple\n" * 14000)

    assert answer.status == 200
    assert "词表太长了，最多 64 KB" in answer.text
    assert 'name="id"' not in answer.text
    assert box_on(answer.text) == ""
    assert 'value="一"' in answer.text, "the name is kept"


async def test_the_words_past_the_two_thousandth_are_named_on_the_check_page(backend):
    answer = await post(
        backend.browser,
        "/wordbooks/preview",
        name="一",
        text="\n".join(word(n) for n in range(2002)),
    )

    assert len(re.findall(r'name="m_\d+"', answer.text)) == 2000
    assert "超出了 2000 个词" in answer.text
    assert "一共 2000 个词" in answer.text


# The check page.


async def test_the_check_page_shows_a_word_and_its_meaning_a_row(backend):
    answer = await post(
        backend.browser, "/wordbooks/preview", name="一", text='apple 苹果\npear 梨"<b>"\ntiger'
    )

    assert answer.status == 200
    assert rows_on(answer.text) == [
        ("apple", "苹果", ""),
        ("pear", '梨"<b>"', ""),
        ("tiger", "", "还没有释义"),
    ]
    assert "<b>" not in answer.text, "a meaning with markup in it is shown as text"
    assert "没有配置 GLM" in answer.text
    assert "还有 1 个没有释义" in answer.text
    assert 'formaction="/wordbooks/back"' in answer.text
    assert 'formaction="/wordbooks/more"' not in answer.text


async def test_a_draft_whose_name_has_markup_in_it_is_shown_as_text(backend):
    answer = await post(backend.browser, "/wordbooks/preview", name="<b>四</b>", text="apple")

    assert "《&lt;b&gt;四&lt;/b&gt;》" in answer.text
    assert "<b>" not in answer.text


async def test_from_the_box_to_the_list_in_three_pages(backend):
    checked = await post(
        backend.browser, "/wordbooks/preview", name="四年级上", text="apple 苹果\npear"
    )
    saved = await post(
        backend.browser, "/wordbooks/save", **{"id": draft_id(checked.text), "m_2": "梨"}
    )

    assert (saved.status, saved.location) == (303, "/wordbooks?result=saved")
    (held,) = await backend.hub._wordbooks.list()
    assert (held.name, [(entry.text, entry.hint) for entry in held.entries]) == (
        "四年级上",
        [("apple", "苹果"), ("pear", "梨")],
    )
    page = await get(backend.browser, saved.location)
    assert "词书已经保存" in page.text
    assert table_on(page.text, 4) == [["四年级上", "2", shown(held.updated.isoformat()), "删除"]]


def draft_id(page: str) -> str:
    found = re.search(r'name="id" value="([^"]+)"', page)
    assert found, "the check page carries its draft's id"
    return found.group(1)


# The 听写 page.


async def test_with_no_rounds_the_dictation_page_says_so(backend):
    page = await get(backend.browser, "/dictation")

    assert page.status == 200
    assert "还没有听写记录" in page.text
    assert "还没有标错的词" in page.text
    assert "孩子自己标的" in page.text, "a mark is the child's own, not a score"
    assert tables_on(page.text) == []
    assert 'href="/api/dictation/export.csv"' in page.text
    assert 'href="/api/dictation/export.xlsx"' in page.text


async def test_the_dictation_page_sums_up_each_source_the_wrong_words_and_the_rounds(backend):
    await backend.hub._wordbooks.put(a_book(("elephant", "大象")))
    gone = WordBook(
        id="wb-000000000099",
        name="已删",
        updated=datetime.fromisoformat(AT),
        entries=(Entry(text="pear", hint="梨"),),
    )
    await backend.hub._wordbooks.put(gone)
    await marks(
        backend.hub,
        line(SESSION, text="elephant"),
        line(SESSION, id=f"{SESSION}-1-2", at="2026-12-16T21:41:22", text="tiger", ok=False),
        line(
            SESSION,
            id=f"{SESSION}-1-3",
            at="2026-12-16T21:41:32",
            text="Elephant",
            ok=False,
            hint=True,
        ),
        line(
            "20261216T214605-431-a7f3",
            source="wrong",
            scope="",
            mode="en",
            at="2026-12-16T21:46:00",
            text="tiger",
        ),
        line(
            "20261216T215000-777-beef",
            source=f"book:{A_BOOK}",
            scope="",
            at="2026-12-16T21:50:00",
            text="pear",
            ok=False,
        ),
        line(
            "20261216T215500-888-cafe",
            source="book:wb-000000000099",
            scope="",
            at="2026-12-16T21:55:00",
            text="pear",
        ),
    )
    await backend.hub._wordbooks.delete(gone.id)

    page = await get(backend.browser, "/dictation")

    sources, wrong, rounds = tables_on(page.text)
    assert table_on(sources, 5) == [
        ["一本已经删除的词书", "1", "1", "1", "0"],
        ["词书《四年级上》", "1", "1", "0", "1"],
        ["错词", "1", "1", "1", "0"],
        ["生词本", "1", "3", "1", "2"],
    ]
    assert table_on(wrong, 3) == [["pear", "1", "1"], ["tiger", "1", "1"], ["Elephant", "1", "1"]]
    assert table_on(rounds, 5) == [
        _round_row("2026-12-16T21:55:00", "一本已经删除的词书", "听中文", right=1, marked=1, of=10),
        _round_row("2026-12-16T21:50:00", "词书《四年级上》", "听中文", right=0, marked=1, of=10),
        _round_row("2026-12-16T21:46:00", "错词", "听英文", right=1, marked=1, of=10),
        _round_row(
            "2026-12-16T21:41:12", "生词本", "听中文", right=1, marked=3, of=10, scope="当天"
        ),
    ]


def _round_row(
    at: str, source: str, mode: str, *, right: int, marked: int, of: int, scope: str = "全部"
) -> list[str]:
    return [shown(at), source, scope, mode, f"对了 {right}，标了 {marked} · 这一轮共 {of} 个词"]


async def test_fifty_rounds_fill_a_page_and_the_rest_are_one_link_away(backend):
    await marks(
        backend.hub,
        *[
            line(
                f"20261216T214005-{number:03d}-a7f3",
                at=f"2026-12-16T21:{40 + number // 60:02d}:{number % 60:02d}",
                text=f"word{number}",
            )
            for number in range(1, 56)
        ],
    )

    first = await get(backend.browser, "/dictation")
    rest = await get(backend.browser, "/dictation?offset=50")

    assert len(table_on(tables_on(first.text)[-1], 5)) == 50
    assert 'href="/dictation?offset=50"' in first.text
    assert len(table_on(tables_on(rest.text)[-1], 5)) == 5
    assert 'href="/dictation">较新的' in rest.text


# Exports, for a parent who is signed in.


async def test_both_lists_download_as_csv_and_excel_for_a_signed_in_parent(backend):
    await backend.hub._wordbooks.put(a_book(("apple", "苹果")))
    await marks(backend.hub, line(SESSION))

    for path in ("/api/wordbooks", "/api/dictation"):
        csv_answer = await get(backend.browser, f"{path}/export.csv")
        assert csv_answer.status == 200, path
        assert csv_answer.body.startswith(b"\xef\xbb\xbf"), "the byte-order mark Excel needs"
        xlsx_answer = await get(backend.browser, f"{path}/export.xlsx")
        assert xlsx_answer.status == 200 and zipfile.is_zipfile(io.BytesIO(xlsx_answer.body)), path

    books = await get(backend.browser, "/api/wordbooks/export.csv")
    opened = list(csv.reader(io.StringIO(books.body.decode("utf-8-sig"))))
    assert opened == [["name", "words", "updated"], ["四年级上", "1", written(AT)]]
