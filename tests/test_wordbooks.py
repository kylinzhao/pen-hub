"""Word books: the box of lines a parent pastes, the store the books live in, the
draft an import is checked in, the brain that fills the meanings, and the routes
the pen and the page use (docs/research/dictation.md sections 3, 4.1 and 4.2).

The brain is never the real one: every asking goes to a fake agent.
"""

import asyncio
import csv
import html
import io
import json
import re
import time
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from types import SimpleNamespace

import pytest

from pen_hub.app import Hub, _take_meanings
from pen_hub.config import Settings
from pen_hub.fallback import AnthropicAgent
from pen_hub.wordbooks import (
    BATCH_S,
    CLICK_S,
    MAX_ENTRIES,
    MAX_NAME_CHARS,
    MEANINGS_PROMPT,
    NO_LETTERS,
    NOT_UNDERSTOOD,
    TOO_LONG,
    TOO_MANY,
    Draft,
    Drafts,
    Entry,
    Folded,
    JsonlWordBookStore,
    Problem,
    Topped,
    WordBook,
    ask_meanings,
    box_text,
    check,
    is_book_id,
    new_book_id,
    parse_lines,
    top_up,
)
from sim.fake_asr import FakeASR
from tests.browser import LOCKED, PASSPHRASE, TOKEN, Browser, post, sign_in, written
from tests.http import call

MINUTE = 60
A_BOOK = "wb-0123456789ab"
AT = "2026-12-16T13:41:12+00:00"


def pairs(text: str) -> list[tuple[str, str]]:
    """What a box parses into, a pair a word."""
    return [(entry.text, entry.hint) for entry in parse_lines(text).entries]


def reasons(text: str) -> list[tuple[int, str, str]]:
    """The lines a box left out: their number, their text, and why."""
    return [(problem.line, problem.text, problem.reason) for problem in parse_lines(text).problems]


def word(number: int) -> str:
    """A word of letters only, another one for each number under 17576."""
    return "word" + "".join(chr(97 + number // 26**k % 26) for k in (2, 1, 0))


def book(identity: str, name: str, *words: str | tuple[str, str], at: str = AT) -> WordBook:
    return WordBook(
        id=identity,
        name=name,
        updated=datetime.fromisoformat(at),
        entries=tuple(
            Entry(text=word, hint="")
            if isinstance(word, str)
            else Entry(text=word[0], hint=word[1])
            for word in words
        ),
    )


# The box: what a line may be.


@pytest.mark.parametrize(
    "separator",
    ["\t", "|", "｜", ",", "，", ":", "：", " "],
    ids=["tab", "bar", "full-bar", "comma", "full-comma", "colon", "full-colon", "space"],
)
def test_a_word_then_its_chinese_after_a_separator_is_one_pair(separator):
    parsed = parse_lines(f"apple{separator}苹果")

    assert parsed.entries == [Entry(text="apple", hint="苹果")]
    assert parsed.problems == parsed.duplicates == []


@pytest.mark.parametrize("line", ["apple : 苹果", "apple， 苹果", "apple  苹果", "apple苹果"])
def test_blanks_around_the_separator_are_not_part_of_the_meaning(line):
    assert pairs(line) == [("apple", "苹果")]


def test_ice_cream_is_one_pair_and_a_word_may_come_alone():
    assert pairs("ice cream 冰淇淋\nice-cream\nmother-in-law 岳母\ndon't 不行") == [
        ("ice cream", "冰淇淋"),
        ("ice-cream", ""),
        ("mother-in-law", "岳母"),
        ("don't", "不行"),
    ]


def test_a_word_twice_is_kept_once_however_it_is_spelt():
    parsed = parse_lines("Apple 苹果\npear\nAPPLE 梨\nPEAR 雪梨\nice cream 冰淇淋\nIce Cream")

    assert parsed.entries == [
        Entry(text="Apple", hint="苹果"),
        Entry(text="pear", hint=""),
        Entry(text="ice cream", hint="冰淇淋"),
    ]
    assert parsed.duplicates == [
        Folded(line=3, text="APPLE"),
        Folded(line=4, text="PEAR"),
        Folded(line=6, text="Ice Cream"),
    ]


def test_a_word_of_forty_letters_is_kept_and_one_more_is_left_out():
    box = "a" * 40 + "\n" + "b" * 41

    assert pairs(box) == [("a" * 40, "")]
    assert reasons(box) == [(2, "b" * 41, TOO_LONG)]


@pytest.mark.parametrize(
    "line", ["---", "'''", "- '", "' -"], ids=["hyphens", "apostrophes", "mixed", "spaced"]
)
def test_a_run_of_apostrophes_and_hyphens_with_no_letter_is_left_out(line):
    assert reasons(line) == [(1, line, NO_LETTERS)]


@pytest.mark.parametrize(
    "line",
    ["3D", "2026 年", "苹果 apple", "apple, pear", "hello  world", "apple.", "café", "apple；苹果"],
    ids=[
        "a-digit-first",
        "a-year",
        "chinese-first",
        "a-comma-then-english",
        "two-spaces",
        "a-full-stop",
        "a-letter-outside-english",
        "a-separator-that-is-not-one",
    ],
)
def test_any_other_line_is_left_out_and_named(line):
    assert reasons(line) == [(1, line, NOT_UNDERSTOOD)]


def test_a_tab_after_the_word_takes_all_that_follows_as_the_meaning():
    assert pairs("apple\tn. 苹果\npear\t") == [("apple", "n. 苹果"), ("pear", "")]


def test_the_apostrophe_a_phone_writes_reads_as_an_apostrophe():
    assert pairs("don’t 不行") == [("don't", "不行")]


def test_a_meaning_longer_than_thirty_characters_is_cut():
    assert pairs("apple " + "很" * 35) == [("apple", "很" * 30)]


def test_blank_lines_are_skipped_and_still_counted():
    parsed = parse_lines("\n\napple\n \n3D\n")

    assert [(entry.text, entry.hint) for entry in parsed.entries] == [("apple", "")]
    assert parsed.problems == [Problem(line=5, text="3D", reason=NOT_UNDERSTOOD)]


def test_the_two_thousandth_word_is_the_last_taken():
    box = "\n".join(word(number) for number in range(MAX_ENTRIES + 2))

    assert pairs(box) == [(word(number), "") for number in range(MAX_ENTRIES)]
    assert reasons(box) == [
        (number, word(number - 1), TOO_MANY) for number in range(MAX_ENTRIES + 1, MAX_ENTRIES + 3)
    ]


def test_a_line_left_out_is_shown_cut_so_a_page_can_hold_it():
    (problem,) = parse_lines("3D" * 100).problems

    assert len(problem.text) == 60


def test_every_draft_comes_back_out_of_the_box_as_it_went_in():
    entries = [
        Entry(text="apple", hint="n. 苹果"),
        Entry(text="ice cream", hint="冰淇淋"),
        Entry(text="don't", hint=""),
        Entry(text="x-ray", hint=": 一种射线"),
        Entry(text="pear", hint="（梨）"),
    ]

    assert (
        box_text(entries)
        == "apple\tn. 苹果\nice cream\t冰淇淋\ndon't\nx-ray\t: 一种射线\npear\t（梨）"
    )
    assert parse_lines(box_text(entries)).entries == entries


# What cannot be a book.


@pytest.mark.parametrize(
    "name, entries, said",
    [
        ("", [Entry(text="apple", hint="")], "名字"),
        ("   ", [Entry(text="apple", hint="")], "名字"),
        ("名" * (MAX_NAME_CHARS + 1), [Entry(text="apple", hint="")], "词书名太长"),
        ("一", [], "一个词也没有"),
        ("一", [Entry(text="w", hint="")] * (MAX_ENTRIES + 1), "最多 200"),
        ("一", [Entry(text="a" * 41, hint="")], "不是一个能听写的词"),
        ("一", [Entry(text="---", hint="")], "不是一个能听写的词"),
        ("一", [Entry(text="apple", hint="很" * 31)], "释义太长"),
    ],
)
def test_what_cannot_be_a_book_is_named(name, entries, said):
    assert said in check(name, entries)


def test_a_name_and_words_within_the_limits_can_be_a_book():
    assert check(" 四年级上 ", [Entry(text="a" * 40, hint="很" * 30)]) == ""


# Ids.


def test_a_book_id_is_wb_and_twelve_lowercase_hexadecimal_characters():
    made = {new_book_id() for _ in range(50)}

    assert len(made) == 50, "no two ids are alike"
    assert all(re.fullmatch(r"wb-[0-9a-f]{12}", identity) for identity in made)
    assert all(is_book_id(identity) for identity in made)


@pytest.mark.parametrize(
    "other",
    [
        "wb-0123456789AB",
        "wb-0123456789a",
        "wb-0123456789abc",
        "wb_0123456789ab",
        "0123456789ab",
        "",
    ],
    ids=["upper-case", "short", "long", "underscore", "no-prefix", "nothing"],
)
def test_nothing_else_is_shaped_like_a_book_id(other):
    assert not is_book_id(other)


# The store.


def lines_of(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


async def test_a_book_is_one_put_line_and_is_read_back(tmp_path):
    path = tmp_path / "wordbooks.jsonl"
    store = JsonlWordBookStore(path)
    saved = book(A_BOOK, "四年级上", ("apple", "苹果"), "pear")

    await store.put(saved)

    assert await store.list() == [saved]
    assert await store.get(A_BOOK) == saved
    assert await store.get("wb-000000000000") is None
    (line,) = lines_of(path)
    assert line["op"] == "put"
    assert datetime.fromisoformat(line["at"])
    assert line["book"] == {
        "id": A_BOOK,
        "name": "四年级上",
        "updated": AT,
        "entries": [{"text": "apple", "hint": "苹果"}, {"text": "pear", "hint": ""}],
    }


async def test_the_latest_line_for_an_id_wins(tmp_path):
    path = tmp_path / "wordbooks.jsonl"
    store = JsonlWordBookStore(path)
    await store.put(book(A_BOOK, "一", "apple", at="2026-12-16T13:00:00+00:00"))
    await store.put(book(A_BOOK, "二", "apple", "pear", at="2026-12-16T13:30:00+00:00"))

    assert [held.name for held in await store.list()] == ["二"]
    assert len(lines_of(path)) == 2, "the first line is still there"
    assert [held.name for held in await JsonlWordBookStore(path).list()] == ["二"]


async def test_a_delete_is_a_line_too(tmp_path):
    path = tmp_path / "wordbooks.jsonl"
    store = JsonlWordBookStore(path)
    await store.put(book(A_BOOK, "一", "apple"))
    await store.put(book("wb-000000000002", "二", "pear"))

    assert await store.delete(A_BOOK) is True
    assert await store.delete(A_BOOK) is False, "there was nothing left to delete"

    assert [held.name for held in await store.list()] == ["二"]
    assert await store.get(A_BOOK) is None
    first, second, third = lines_of(path)
    assert (first["op"], second["op"], third["op"]) == ("put", "put", "delete")
    assert third["id"] == A_BOOK
    assert datetime.fromisoformat(third["at"])
    assert [held.name for held in await JsonlWordBookStore(path).list()] == ["二"]


async def test_a_book_that_breaks_the_limits_is_refused_and_nothing_is_written(tmp_path):
    path = tmp_path / "wordbooks.jsonl"
    store = JsonlWordBookStore(path)

    with pytest.raises(ValueError, match="词书名太长"):
        await store.put(book(A_BOOK, "名" * 41, "apple"))

    assert not path.exists()
    assert await store.list() == []


async def test_a_line_that_does_not_decode_is_skipped(tmp_path):
    path = tmp_path / "wordbooks.jsonl"
    good = {
        "op": "put",
        "at": AT,
        "book": {
            "id": A_BOOK,
            "name": "好",
            "updated": AT,
            "entries": [{"text": "apple", "hint": ""}],
        },
    }
    unreadable = {**good, "book": {**good["book"], "entries": "oops"}}
    over = {**good, "book": {**good["book"], "name": "名" * 41}}
    path.write_text(
        "".join(
            line + "\n"
            for line in ("not json", json.dumps(unreadable), json.dumps(over), json.dumps(good))
        ),
        encoding="utf-8",
    )

    assert [held.name for held in await JsonlWordBookStore(path).list()] == ["好"]


async def test_the_books_are_newest_first_and_may_be_searched_by_name(tmp_path):
    store = JsonlWordBookStore(tmp_path / "wordbooks.jsonl")
    await store.put(book("wb-000000000001", "Unit 1", "apple", at="2026-12-16T13:00:00+00:00"))
    await store.put(book("wb-000000000002", "Unit 2", "pear", at="2026-12-16T13:30:00+00:00"))
    await store.put(book("wb-000000000003", "四年级上", "tiger", at="2026-12-16T13:15:00+00:00"))

    assert [held.name for held in await store.list()] == ["Unit 2", "四年级上", "Unit 1"]
    assert [held.name for held in await store.list("UNIT")] == ["Unit 2", "Unit 1"]


# Drafts: whose, how long, how many.


def test_a_draft_belongs_to_the_session_that_opened_it():
    drafts = Drafts()
    draft = drafts.open("first", "一", parse_lines("apple"), now=0.0)

    assert drafts.get("first", draft.id, now=1.0) is draft
    assert drafts.get("second", draft.id, now=1.0) is None
    assert drafts.get("first", "made up", now=1.0) is None


def test_a_draft_is_kept_thirty_minutes_from_its_last_use():
    # A look is a use, so each answer comes from a draft of its own.
    def alive_at(moment: float) -> bool:
        drafts = Drafts()
        draft = drafts.open("session", "一", parse_lines("apple"), now=0.0)
        assert drafts.get("session", draft.id, now=29 * MINUTE) is draft
        return drafts.get("session", draft.id, now=moment) is not None

    assert alive_at(59 * MINUTE - 1)
    assert not alive_at(59 * MINUTE)


def test_a_session_keeps_five_drafts_and_the_oldest_goes():
    drafts = Drafts()
    ids = [drafts.open("session", str(n), parse_lines("apple"), now=float(n)).id for n in range(6)]
    other = drafts.open("another", "六", parse_lines("apple"), now=10.0)

    assert drafts.get("session", ids[0], now=10.0) is None, "the first of six"
    assert all(drafts.get("session", identity, now=10.0) is not None for identity in ids[1:])
    assert drafts.get("another", other.id, now=10.0) is other, "another session's are not counted"


def test_a_draft_that_became_a_book_is_remembered_as_saved_for_its_session():
    drafts = Drafts()
    draft = drafts.open("session", "一", parse_lines("apple"), now=0.0)

    drafts.forget(draft.id, now=1.0)

    assert drafts.get("session", draft.id, now=2.0) is None
    assert drafts.was_saved("session", draft.id, now=2.0)
    assert not drafts.was_saved("another", draft.id, now=2.0)
    assert not drafts.was_saved("session", "made up", now=2.0)
    assert not drafts.was_saved("session", draft.id, now=1.0 + 30 * MINUTE)


# The brain, which is a fake here.


def numbered_back(question: str) -> str:
    """An answer in the form asked for: each numbered word gets `义` and its number."""
    return "\n".join(
        f"{number}\t义{number}"
        for number, _ in (line.split("\t", 1) for line in question.splitlines())
    )


class FakeBrain:
    """The brain as a test needs it: it remembers what it was asked, and answers
    by a rule over the question, or fails, or hangs."""

    def __init__(
        self,
        answer: Callable[[str], str] | None = None,
        *,
        fail: Exception | None = None,
        hang_s: float = 0.0,
    ) -> None:
        self.questions: list[str] = []
        self.answer = answer or numbered_back
        self.fail = fail
        self.hang_s = hang_s

    def ask(self, history, question: str) -> AsyncIterator[str]:
        return self._ask(question)

    async def healthy(self) -> bool:
        return True

    async def _ask(self, question: str) -> AsyncIterator[str]:
        self.questions.append(question)
        if self.hang_s:
            await asyncio.sleep(self.hang_s)
        if self.fail is not None:
            raise self.fail
        yield self.answer(question)


def listed(*words: str) -> str:
    """The numbered list the hub sends the brain."""
    return "\n".join(f"{number}\t{word}" for number, word in enumerate(words, start=1))


FIFTY = [f"word{number}" for number in range(50)]


async def test_fifty_words_are_asked_as_a_numbered_list_two_batches_of_twenty_five():
    brain = FakeBrain()

    got = await ask_meanings(brain, FIFTY)

    assert brain.questions == [listed(*FIFTY[:25]), listed(*FIFTY[25:])]
    assert got.found == {number: f"义{number % 25 + 1}" for number in range(50)}
    assert (got.answered, got.silent) == (50, 0)


async def test_an_answer_whose_numbers_are_not_the_rows_is_dropped_row_by_row():
    brain = FakeBrain(
        answer=lambda question: (
            "0\t零\n1\t苹果\n2\t一\n2\t再来一次\n26\t多出来的\nthree\t三\n4\n5 \t**梨**\n这是废话\n"
        )
    )

    got = await ask_meanings(brain, FIFTY[:25])

    assert got.found == {0: "苹果", 1: "一", 4: "梨"}
    assert (got.answered, got.silent) == (25, 0)


async def test_a_meaning_from_the_brain_is_cut_at_twelve_characters():
    brain = FakeBrain(answer=lambda question: "1\t" + "长" * 20)

    assert (await ask_meanings(brain, ["apple"])).found == {0: "长" * 12}


async def test_a_brain_that_does_not_answer_leaves_every_word_empty_and_stops_the_asking():
    brain = FakeBrain(fail=TimeoutError("the brain did not answer in time"))

    got = await ask_meanings(brain, FIFTY)

    assert got.found == {}
    assert (got.answered, got.silent) == (0, 50)
    assert len(brain.questions) == 1, "the second batch is not asked once the first is not answered"


async def test_a_brain_that_hangs_is_given_up_on_at_the_batchs_bound():
    brain = FakeBrain(hang_s=30.0)
    started = time.monotonic()

    got = await ask_meanings(brain, ["apple"], batch_s=0.05, click_s=1.0)

    assert time.monotonic() - started < 1.0
    assert (got.found, got.answered, got.silent) == ({}, 0, 1)


async def test_the_whole_asking_is_bounded_too():
    # Each batch answers within its own bound; the second runs past the click's.
    brain = FakeBrain(hang_s=0.5)

    got = await ask_meanings(brain, FIFTY, batch_s=2.0, click_s=1.0)

    assert brain.questions == [listed(*FIFTY[:25]), listed(*FIFTY[25:])]
    assert (len(got.found), got.answered, got.silent) == (25, 25, 25), (
        "the first batch, and not the second"
    )


def empty_draft(count: int, *, with_meaning: int = -1) -> Draft:
    return Draft(
        id="draft",
        session="session",
        name="一",
        entries=[
            Entry(text=f"word{number}", hint="梨" if number == with_meaning else "")
            for number in range(count)
        ],
        problems=[],
        duplicates=[],
    )


async def test_topping_up_asks_for_the_next_fifty_empty_words_and_none_twice():
    brain = FakeBrain()
    draft = empty_draft(60, with_meaning=1)

    first = await top_up(draft, brain)

    assert first == Topped(configured=True, asked=50, found=50, silent=0)
    wanted = [f"word{n}" for n in range(51) if n != 1]
    assert brain.questions == [listed(*wanted[:25]), listed(*wanted[25:])]
    assert draft.missing == 9
    assert draft.asked == 51

    second = await top_up(draft, brain)

    assert second == Topped(configured=True, asked=9, found=9, silent=0)
    assert brain.questions[-1] == listed(*(f"word{n}" for n in range(51, 60)))
    assert (await top_up(draft, brain)).asked == 0
    assert len(brain.questions) == 3, "two batches, then one, then none"


async def test_a_word_the_parent_cleared_and_one_the_brain_left_are_not_asked_again():
    brain = FakeBrain(answer=lambda question: "1\t苹果\n2\t梨\n")
    draft = empty_draft(30)
    await top_up(draft, brain)
    draft.entries[0] = Entry(text="word0", hint="")

    again = await top_up(draft, brain)

    assert (again.asked, len(brain.questions)) == (0, 2), "every word has had its one asking"
    assert [(entry.text, entry.hint) for entry in draft.entries[:3]] == [
        ("word0", ""),
        ("word1", "梨"),
        ("word2", ""),
    ]


async def test_with_no_brain_the_draft_stays_as_it_is():
    draft = empty_draft(3)

    assert await top_up(draft, None) == Topped(configured=False, asked=0, found=0, silent=0)
    assert draft.missing == 3


# The routes the pen uses.


@pytest.fixture
async def pen_door(tmp_path):
    """The hub's door as the pen reaches it: behind the bearer token."""
    settings = Settings(
        api_token=TOKEN,
        wordbooks_path=str(tmp_path / "wordbooks.jsonl"),
        dictation_path=str(tmp_path / "dictation.jsonl"),
    )
    hub = Hub(settings, asr=FakeASR(), agent=None)
    await hub._http.start("127.0.0.1", 0)
    yield hub
    await hub._http.stop()


def as_pen(hub, path: str, body: dict | None = None):
    return asyncio.to_thread(
        call, f"{hub.http_url}{path}", body, {"Authorization": f"Bearer {TOKEN}"}
    )


async def test_the_book_routes_ask_for_the_bearer_token(pen_door):
    url = pen_door.http_url

    for path in ("/api/pen/wordbooks", f"/api/pen/wordbooks/{A_BOOK}", "/api/wordbooks/export.csv"):
        status, body = await asyncio.to_thread(call, url + path)
        assert (status, json.loads(body)) == (401, {"error": "missing or wrong bearer token"}), path
    status, _ = await asyncio.to_thread(call, f"{url}/api/pen/dictation/results", {"marks": []})
    assert status == 401


async def test_the_pen_lists_every_book_by_id_name_time_and_count(pen_door):
    await pen_door._wordbooks.put(book(A_BOOK, "四年级上", ("apple", "苹果"), "pear"))
    await pen_door._wordbooks.put(
        book("wb-000000000002", "二", "tiger", at="2026-12-16T12:00:00+00:00")
    )

    status, body = await as_pen(pen_door, "/api/pen/wordbooks")

    assert status == 200
    assert json.loads(body) == {
        "ok": True,
        "books": [
            {"id": A_BOOK, "name": "四年级上", "updated": AT, "count": 2},
            {
                "id": "wb-000000000002",
                "name": "二",
                "updated": "2026-12-16T12:00:00+00:00",
                "count": 1,
            },
        ],
    }


@pytest.mark.parametrize(
    "suffix",
    [
        "wb-0123456789a",
        "wb-0123456789abc",
        "wb-0123456789AB",
        "wb_0123456789ab",
        "0123456789ab",
        "wb-0123456789ab/words",
        "wb-0123456789ab/",
        "",
    ],
    ids=[
        "short",
        "long",
        "upper-case",
        "underscore",
        "no-prefix",
        "more-after",
        "a-slash",
        "nothing",
    ],
)
async def test_a_suffix_that_is_not_one_book_id_is_404(pen_door, suffix):
    await pen_door._wordbooks.put(book(A_BOOK, "四年级上", "apple"))

    status, body = await as_pen(pen_door, f"/api/pen/wordbooks/{suffix}")

    assert status == 404
    assert json.loads(body)["error"]


async def test_a_book_id_the_hub_does_not_have_is_404_and_one_it_has_is_the_book(pen_door):
    status, body = await as_pen(pen_door, f"/api/pen/wordbooks/{A_BOOK}")
    assert (status, json.loads(body)) == (404, {"error": "no such word book"})

    await pen_door._wordbooks.put(book(A_BOOK, "四年级上", ("apple", "苹果"), "pear"))
    status, body = await as_pen(pen_door, f"/api/pen/wordbooks/{A_BOOK}")

    assert status == 200
    assert json.loads(body) == {
        "ok": True,
        "book": {
            "id": A_BOOK,
            "name": "四年级上",
            "updated": AT,
            "entries": [{"text": "apple", "hint": "苹果"}, {"text": "pear", "hint": ""}],
        },
    }


async def test_the_books_download_as_csv_and_excel(pen_door):
    await pen_door._wordbooks.put(book(A_BOOK, "四年级上", ("apple", "苹果"), "pear"))

    status, body = await as_pen(pen_door, "/api/wordbooks/export.csv")

    assert status == 200
    opened = list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))
    assert opened == [["name", "words", "updated"], ["四年级上", "2", written(AT)]]
    status, body = await as_pen(pen_door, "/api/wordbooks/export.xlsx")
    assert (status, body[:2]) == (200, b"PK"), "an Excel file is a zip"


# The draft's round trip through the pages, with a browser signed in.


def draft_id_on(page: str) -> str:
    found = re.search(r'name="id" value="([^"]+)"', page)
    assert found, "the check page carries its draft's id"
    return found.group(1)


def meanings_on(page: str) -> dict[str, str]:
    """The check page's inputs by name, as a browser would post them."""
    return {
        name: html.unescape(value)
        for name, value in re.findall(r'name="(m_\d+)" value="([^"]*)"', page)
    }


def box_on(page: str) -> str:
    found = re.search(r"<textarea[^>]*>(.*?)</textarea>", page, flags=re.S)
    assert found, "the page has the box"
    return html.unescape(found.group(1))


def settings_for(tmp_path, **more: object) -> Settings:
    paths = {
        "wordbooks_path": str(tmp_path / "wordbooks.jsonl"),
        "dictation_path": str(tmp_path / "dictation.jsonl"),
    }
    return Settings(**{**LOCKED, **paths, **more})


GLM_FOR_TESTS = {
    "fallback_base_url": "http://127.0.0.1:9/v1",
    "fallback_api_key": "a-key-nobody-answers",
    "fallback_model": "glm-for-tests",
}


@pytest.fixture
async def parent(tmp_path, monkeypatch):
    """The backend behind its passphrase, a browser let in, and a brain that answers at once."""
    hub = Hub(settings_for(tmp_path, **GLM_FOR_TESTS), asr=FakeASR(), agent=None)
    brain = FakeBrain()
    monkeypatch.setattr(hub, "_meanings_brain", lambda: brain)
    await hub._http.start("127.0.0.1", 0)
    browser = await sign_in(hub)
    yield SimpleNamespace(hub=hub, browser=browser, brain=brain)
    await hub._http.stop()


@pytest.fixture
async def no_brain(tmp_path):
    """The backend with no fallback configured: nobody is asked."""
    hub = Hub(settings_for(tmp_path), asr=FakeASR(), agent=None)
    await hub._http.start("127.0.0.1", 0)
    browser = await sign_in(hub)
    yield SimpleNamespace(hub=hub, browser=browser)
    await hub._http.stop()


async def preview(backend, text: str, name: str = "四年级上") -> str:
    answer = await post(backend.browser, "/wordbooks/preview", name=name, text=text)
    assert answer.status == 200
    assert 'name="id"' in answer.text, "the box became a draft: " + said_on(answer.text)
    return answer.text


def said_on(page: str) -> str:
    """What a page says, one line a run of text, as test_backend_door.py reads it."""
    body = page.partition("<body>")[2]
    return "\n".join(found.strip() for found in re.findall(r">([^<]*)<", body) if found.strip())


async def held_books(backend) -> list[WordBook]:
    return list(await backend.hub._wordbooks.list())


async def save(backend, page: str, **meanings: str):
    return await post(backend.browser, "/wordbooks/save", id=draft_id_on(page), **meanings)


async def test_the_check_page_shows_every_word_with_its_meaning_in_its_own_input(parent):
    page = await preview(parent, "apple 苹果\npear\nice cream")

    assert meanings_on(page) == {"m_1": "苹果", "m_2": "义1", "m_3": "义2"}
    assert "《四年级上》一共 3 个词" in page
    assert "GLM 补上了 2 个释义" in page
    names = re.findall(r'<input[^>]*name="([^"]+)"', page)
    assert sorted(names) == ["id", "m_1", "m_2", "m_3"], (
        "only the draft's id and the meanings go back"
    )
    assert "<textarea" not in page


async def test_a_meaning_changed_on_the_page_is_what_the_book_holds(parent):
    page = await preview(parent, "apple 苹果\npear")

    saved = await save(parent, page, m_1="一种水果", m_2="梨子")

    assert (saved.status, saved.location) == (303, "/wordbooks?result=saved")
    (held,) = await held_books(parent)
    assert (held.name, held.entries) == (
        "四年级上",
        (Entry(text="apple", hint="一种水果"), Entry(text="pear", hint="梨子")),
    )
    assert is_book_id(held.id)


async def test_a_meaning_cleared_on_the_page_is_empty_on_purpose_and_stays_empty(parent):
    words = [word(number) for number in range(55)]
    page = await preview(parent, f"{words[0]} 梨\n" + "\n".join(words[1:]))
    assert meanings_on(page)["m_1"] == "梨"

    again = await post(
        parent.browser, "/wordbooks/more", id=draft_id_on(page), **{**meanings_on(page), "m_1": ""}
    )

    assert again.status == 200
    filled = meanings_on(again.text)
    assert filled["m_1"] == "", "cleared, and not filled again"
    assert filled["m_52"] == "义1", "the four words not yet asked were"
    assert parent.brain.questions[-1] == listed(*words[51:55])
    saved = await save(parent, again.text, **filled)
    assert (saved.status, saved.location) == (303, "/wordbooks?result=saved")
    (held,) = await held_books(parent)
    assert (held.entries[0], held.entries[1].hint) == (Entry(text=words[0], hint=""), "义1")


async def test_back_to_the_box_brings_the_meanings_along(parent):
    page = await preview(parent, "apple 苹果\npear\nElephant")

    back = await post(parent.browser, "/wordbooks/back", id=draft_id_on(page), m_2="梨子", m_3="")

    assert back.status == 200
    assert box_on(back.text) == "apple\t苹果\npear\t梨子\nElephant"
    assert 'value="四年级上"' in back.text, "the name comes back too"
    assert "带回输入框" in back.text


async def test_back_to_the_box_names_the_lines_that_were_left_out(parent):
    page = await preview(parent, "apple\n2026 年\npear\nPear")

    back = await post(parent.browser, "/wordbooks/back", id=draft_id_on(page), **meanings_on(page))

    assert back.status == 200
    assert box_on(back.text) == "apple\t义1\npear\t义2"
    assert "第 2 行「2026 年」没有看懂" in back.text
    assert "1 行的词和前面重复" in back.text


async def test_more_asks_the_brain_for_the_next_fifty(parent):
    page = await preview(parent, "\n".join(word(number) for number in range(60)))
    first = meanings_on(page)
    assert (first["m_1"], first["m_26"], first["m_51"]) == ("义1", "义1", "")
    assert 'formaction="/wordbooks/more"' in page

    more = await post(parent.browser, "/wordbooks/more", id=draft_id_on(page), **first)

    assert more.status == 200
    assert parent.brain.questions[-1] == listed(*(word(n) for n in range(50, 60)))
    after = meanings_on(more.text)
    assert "" not in after.values(), "every word has a meaning now"
    assert (after["m_51"], after["m_60"]) == ("义1", "义10")
    assert 'formaction="/wordbooks/more"' not in more.text, "and nothing is left to ask"


async def test_a_second_save_of_the_same_draft_makes_no_second_book(parent):
    page = await preview(parent, "apple\npear")

    first = await save(parent, page, m_1="苹果", m_2="梨")
    second = await save(parent, page, m_1="苹果", m_2="梨")

    assert (
        (first.status, first.location)
        == (second.status, second.location)
        == (
            303,
            "/wordbooks?result=saved",
        )
    ), "the second tap is told the book was saved"
    assert len(await held_books(parent)) == 1


async def test_another_sessions_draft_is_refused(parent):
    page = await preview(parent, "apple")
    stranger = Browser(parent.hub.http_url)
    assert (await post(stranger, "/login", passphrase=PASSPHRASE)).status == 303

    answer = await post(stranger, "/wordbooks/save", id=draft_id_on(page), m_1="苹果")

    assert (answer.status, answer.location) == (303, "/wordbooks?result=gone")
    assert await held_books(parent) == []


async def test_a_draft_past_its_half_hour_is_refused(parent, monkeypatch):
    monkeypatch.setattr(Drafts, "KEEP_S", 0.0)
    page = await preview(parent, "apple")

    answer = await save(parent, page, m_1="苹果")

    assert (answer.status, answer.location) == (303, "/wordbooks?result=gone")
    assert await held_books(parent) == []


async def test_a_post_that_names_no_draft_is_refused(parent):
    await preview(parent, "apple")

    answer = await post(parent.browser, "/wordbooks/save", m_1="苹果")
    forgotten = await post(parent.browser, "/wordbooks/save", id="made-up", m_1="苹果")

    assert answer.location == forgotten.location == "/wordbooks?result=gone"
    assert await held_books(parent) == []


async def test_with_no_brain_configured_the_page_says_so_and_the_words_stay_empty(no_brain):
    page = await preview(no_brain, "apple\npear")

    assert meanings_on(page) == {"m_1": "", "m_2": ""}
    assert "没有配置 GLM" in page
    assert 'formaction="/wordbooks/more"' not in page, "there is nobody to ask again"
    saved = await save(no_brain, page, m_1="", m_2="")
    assert (saved.status, saved.location) == (303, "/wordbooks?result=saved")
    (held,) = await held_books(no_brain)
    assert held.entries == (Entry(text="apple", hint=""), Entry(text="pear", hint=""))


async def test_a_brain_that_does_not_answer_leaves_the_words_empty_and_the_page_says_so(parent):
    parent.brain.fail = TimeoutError("the brain did not answer in time")

    page = await preview(parent, "apple\npear")

    assert meanings_on(page) == {"m_1": "", "m_2": ""}
    assert "没有回答" in page
    assert 'formaction="/wordbooks/more"' in page, "it can be tried again"
    saved = await save(parent, page, m_1="", m_2="")
    assert (saved.status, saved.location) == (303, "/wordbooks?result=saved")


def test_the_brain_is_glm_from_the_fallback_settings_with_no_tool(tmp_path):
    settings = Settings(
        **GLM_FOR_TESTS,
        wsa_api_key="a-search-key",
        wordbooks_path=str(tmp_path / "wordbooks.jsonl"),
    )

    agent = Hub(settings, asr=FakeASR(), agent=None)._meanings_brain()

    assert isinstance(agent, AnthropicAgent)
    assert (agent._base_url, agent._api_key, agent._model) == (
        "http://127.0.0.1:9/v1",
        "a-key-nobody-answers",
        "glm-for-tests",
    )
    assert agent._wsa_api_key == "", "no tool: the search key is not given"
    assert (agent._timeout_s, agent._system_prompt) == (BATCH_S, MEANINGS_PROMPT)
    assert Hub(Settings(), asr=FakeASR(), agent=None)._meanings_brain() is None
    assert (BATCH_S, CLICK_S) == (12.0, 30.0)


# What the review of 2026-12-17 found.


async def test_two_toppings_up_at_once_ask_for_different_words():
    brain = FakeBrain(hang_s=0.05)
    draft = empty_draft(100, with_meaning=1)

    await asyncio.gather(top_up(draft, brain), top_up(draft, brain))

    asked = [word for question in brain.questions for word in question.splitlines()]
    assert len(asked) == len(set(asked)) == 99, "every empty word once, none twice"
    assert draft.missing == 0, "and every one of them got its meaning"


class Gated(FakeBrain):
    """A brain that holds its answer until the test lets it go."""

    def __init__(self) -> None:
        super().__init__()
        self.asked = asyncio.Event()
        self.go = asyncio.Event()

    async def _ask(self, question: str) -> AsyncIterator[str]:
        self.questions.append(question)
        self.asked.set()
        await self.go.wait()
        yield self.answer(question)


async def test_a_meaning_typed_while_the_brain_thinks_is_kept():
    brain = Gated()
    draft = empty_draft(10)
    thinking = asyncio.create_task(top_up(draft, brain))
    await brain.asked.wait()
    draft.entries[5] = Entry(text="word5", hint="手打的")
    brain.go.set()

    await thinking

    assert draft.entries[5].hint == "手打的", "the parent's words are not written over"
    assert draft.entries[6].hint == "义7", "the rows around it have the brain's"


async def test_a_meaning_the_parent_cleared_on_purpose_is_not_asked_for():
    brain = FakeBrain()
    draft = empty_draft(5, with_meaning=2)
    _take_meanings(draft, {"m_3": ""})

    await top_up(draft, brain)

    asked = [word for question in brain.questions for word in question.splitlines()]
    assert "word2" not in asked, "cleared is cleared"
    assert draft.entries[2].hint == ""
