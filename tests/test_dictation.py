"""The marks of 听写 rounds: what the pen posts, what the store takes and what it
refuses, what it makes of them, and the routes (docs/research/dictation.md
sections 2.5 and 4.1).

The clocks are read from the lines themselves, so no check waits for time to pass.
"""

import asyncio
import csv
import io
import json
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook

from pen_hub.app import Hub
from pen_hub.config import Settings
from pen_hub.dictation import (
    Batch,
    JsonlMarkStore,
    Rejected,
    Round,
    Source,
    Tally,
    by_source,
    marks_of,
    rounds_of,
)
from pen_hub.wordbooks import Entry, JsonlWordBookStore, WordBook
from sim.fake_asr import FakeASR
from tests.browser import TOKEN
from tests.http import call

SESSION = "20261216T214005-431-a7f3"
A_BOOK = "wb-0123456789ab"
NO_SOURCE = 'needs "source" to be "words", "wrong" or "book:<id>" of a word book the hub has'


def line(place: int = 1, **changes: object) -> dict:
    """A mark as the pen writes it (design 2.5): a word of the first round of a
    session, marked right. `place` is the word's place in the round."""
    mark = {
        "id": f"{SESSION}-1-{place}",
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


def without(name: str) -> dict:
    return {key: value for key, value in line().items() if key != name}


def at(wall_clock: str) -> datetime:
    """A time the pen writes, as the hub reads it: its own wall-clock, given the offset."""
    return datetime.fromisoformat(wall_clock).astimezone()


def named(place: int) -> str:
    return f"{SESSION}-1-{place}"


def a_book() -> WordBook:
    return WordBook(
        id=A_BOOK,
        name="四年级上",
        updated=datetime.fromisoformat("2026-12-16T13:41:12+00:00"),
        entries=(Entry(text="elephant", hint="大象"),),
    )


async def store_with(tmp_path: Path, *lines: object) -> list:
    """The marks a store holds newest first, after it took `lines`."""
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")
    await store.add_many(lines)
    return list(await store.recent())


# The body of a batch.


@pytest.mark.parametrize(
    "body, lines",
    [({"marks": ["a"]}, ["a"]), ({"results": ["b"]}, ["b"]), (["c"], ["c"])],
    ids=["marks", "results", "alone"],
)
def test_the_lines_are_taken_under_either_key_or_as_the_whole_body(body, lines):
    assert marks_of(body) == lines


@pytest.mark.parametrize("body", [{}, {"marks": "oops"}, {"results": None}, "not a batch", None])
def test_a_body_that_is_no_batch_at_all_is_refused(body):
    with pytest.raises(ValueError, match='"marks" array'):
        marks_of(body)


# The store.


async def test_a_whole_line_is_taken_and_written_as_it_came(tmp_path):
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")

    batch = await store.add_many([line(1), line(2, ok=False, hint=True, text="tiger")])

    when = at("2026-12-16T21:41:12").isoformat()
    assert batch == Batch(taken=[named(1), named(2)], rejected=[], added=2)
    written = [
        json.loads(found) for found in (tmp_path / "dictation.jsonl").read_text().splitlines()
    ]
    assert written == [
        {**line(1), "at": when},
        {**line(2, ok=False, hint=True, text="tiger"), "at": when},
    ]


async def test_a_line_the_store_already_has_is_taken_again_and_written_once(tmp_path):
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")
    await store.add_many([line(1), line(2)])

    again = await store.add_many([line(1, ok=False), line(2), line(3)])

    assert again == Batch(taken=[named(1), named(2), named(3)], rejected=[], added=1)
    assert len((tmp_path / "dictation.jsonl").read_text().splitlines()) == 3
    held = {mark.id: mark for mark in await store.recent()}
    assert held[named(1)].ok is True, "the first line with an id wins, as it does for lookups"


BAD_LINES = [
    ("a string", "junk", "", "is not an object"),
    ("no id", without("id"), "", 'needs a non-empty "id" string'),
    ("a blank id", line(id="  "), "  ", 'needs a non-empty "id" string'),
    ("an id of 81", line(id="x" * 81), "x" * 81, 'has an "id" longer than 80 characters'),
    ("no text", without("text"), named(1), 'needs a non-empty "text" string'),
    ("a text of 41", line(text="a" * 41), named(1), 'has a "text" longer than 40 characters'),
    ("ok missing", without("ok"), named(1), 'needs "ok" as true or false'),
    ("ok as 1", line(ok=1), named(1), 'needs "ok" as true or false'),
    ("a source from nowhere", line(source="list"), named(1), NO_SOURCE),
    ("a book the hub does not have", line(source=f"book:{A_BOOK}"), named(1), NO_SOURCE),
    ("a book with no id", line(source="book:"), named(1), NO_SOURCE),
    ("a mode that is not", line(mode="en-US"), named(1), 'needs "mode" to be "en" or "zh"'),
    ("no scope", without("scope"), named(1), 'needs "scope" as a string of at most 16 characters'),
    (
        "a long scope",
        line(scope="s" * 17),
        named(1),
        'needs "scope" as a string of at most 16 characters',
    ),
    (
        "a gap that is not a number",
        line(gap="10"),
        named(1),
        'needs "gap" as a whole number of 1 or more',
    ),
    ("a gap of zero", line(gap=0), named(1), 'needs "gap" as a whole number of 1 or more'),
    ("a gap of true", line(gap=True), named(1), 'needs "gap" as a whole number of 1 or more'),
    ("a round of zero", line(round=0), named(1), 'needs "round" as a whole number of 1 or more'),
    ("nothing held", line(of=0), named(1), 'needs "of" as a whole number of 1 or more'),
    ("hint as 0", line(hint=0), named(1), 'needs "hint" as true or false'),
    ("no time", without("at"), named(1), 'needs "at" as an ISO 8601 string'),
    ("a time that is not", line(at="yesterday"), named(1), 'has an "at" that is not ISO 8601'),
]


@pytest.mark.parametrize(
    "bad, identity, error", [row[1:] for row in BAD_LINES], ids=[row[0] for row in BAD_LINES]
)
async def test_a_line_that_is_not_whole_is_refused_with_its_reason(tmp_path, bad, identity, error):
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")

    batch = await store.add_many([bad])

    assert batch == Batch(taken=[], rejected=[Rejected(id=identity, error=error)], added=0)
    assert not (tmp_path / "dictation.jsonl").exists()


@pytest.mark.parametrize(
    "whole",
    [
        line(id="x" * 80),
        line(text="a" * 40),
        line(scope="s" * 16),
        line(scope=""),
        line(source="wrong"),
        line(mode="en", gap=20, round=3, of=200, hint=True, ok=False),
        line(at="2026-12-16T13:41:12+00:00"),
    ],
    ids=[
        "an id of 80",
        "a text of 40",
        "a scope of 16",
        "no scope",
        "the wrong words",
        "the other choices",
        "a time with its offset",
    ],
)
async def test_what_a_line_may_be_at_its_edges_is_taken(tmp_path, whole):
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")

    batch = await store.add_many([whole])

    assert batch.added == 1
    assert batch.rejected == []


async def test_a_batch_is_never_refused_as_a_whole(tmp_path):
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")

    batch = await store.add_many(
        [line(1), line(2, ok="yes"), line(3), "junk", line(4, source=f"book:{A_BOOK}"), line(5)]
    )

    assert batch.taken == [named(1), named(3), named(5)]
    assert [(one.id, one.error) for one in batch.rejected] == [
        (named(2), 'needs "ok" as true or false'),
        ("", "is not an object"),
        (named(4), NO_SOURCE),
    ]
    assert batch.added == 3
    assert len(batch.taken) + len(batch.rejected) == 6, "every line is named once"


async def test_an_id_is_taken_and_named_exactly_as_it_came(tmp_path):
    # The pen finds its own line in the answer by this very string, so the hub
    # neither trims it nor makes it over, whatever else it thinks of the line.
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")
    padded = f"  {named(1)}  "

    taken = await store.add_many([line(id=padded)])
    refused = await store.add_many([line(id="x" * 81)])

    assert taken.taken == [padded]
    assert [held.id for held in await store.recent()] == [padded]
    assert refused.rejected[0].id == "x" * 81


async def test_the_same_line_twice_in_one_batch_is_written_once_and_named_twice(tmp_path):
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")

    batch = await store.add_many([line(1), line(1)])

    assert batch == Batch(taken=[named(1), named(1)], rejected=[], added=1)


async def test_a_mark_of_a_word_book_is_taken_while_the_hub_has_the_book(tmp_path):
    books = JsonlWordBookStore(tmp_path / "wordbooks.jsonl")
    store = JsonlMarkStore(tmp_path / "dictation.jsonl", books=books)
    of_a_book = line(1, source=f"book:{A_BOOK}")

    assert (await store.add_many([of_a_book])).taken == [], "the hub does not have the book yet"

    await books.put(a_book())
    assert (await store.add_many([of_a_book])).added == 1

    await books.delete(A_BOOK)

    assert (await store.add_many([line(2, source=f"book:{A_BOOK}")])).rejected, "the book is gone"
    assert [held.source for held in await store.recent()] == [f"book:{A_BOOK}"], (
        "the mark taken before stays"
    )


async def test_a_store_restarted_reads_the_marks_the_file_holds(tmp_path):
    path = tmp_path / "dictation.jsonl"
    store = JsonlMarkStore(path)
    await store.add_many([line(1), line(2, at="2026-12-16T21:41:13")])
    with path.open("a", encoding="utf-8") as file:
        file.write("not json\n" + json.dumps(line(9, at="not a time")) + "\n")

    again = JsonlMarkStore(path)

    assert [held.id for held in await again.recent()] == [named(2), named(1)]
    assert (await again.add_many([line(3), line(1)])).added == 1, "and knows the ones it holds"


async def test_a_mark_of_a_book_whose_book_is_gone_is_read_back(tmp_path):
    books = JsonlWordBookStore(tmp_path / "wordbooks.jsonl")
    await books.put(a_book())
    store = JsonlMarkStore(tmp_path / "dictation.jsonl", books=books)
    await store.add_many([line(1, source=f"book:{A_BOOK}")])
    await books.delete(A_BOOK)

    again = JsonlMarkStore(tmp_path / "dictation.jsonl")

    assert [held.source for held in await again.recent()] == [f"book:{A_BOOK}"]


async def test_marks_are_newest_first_by_their_time_and_then_by_arrival(tmp_path):
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")
    await store.add_many(
        [
            line(1, at="2026-12-16T21:41:13"),
            line(2, at="2026-12-16T21:41:12"),
            line(3, at="2026-12-16T21:41:12"),
        ]
    )

    assert [mark.id for mark in await store.recent()] == [named(1), named(3), named(2)]
    assert [mark.id for mark in await store.matching("ELE")] == [named(1), named(3), named(2)]
    assert await store.matching("tiger") == []


# What the store makes of the marks.


async def test_a_word_is_counted_right_and_wrong_across_sources_and_spellings(tmp_path):
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")
    await store.add_many(
        [
            line(1, text="Elephant", ok=True),
            line(2, text="elephant", ok=False),
            line(3, text="elephant", ok=True),
            line(4, text="tiger", ok=False),
        ]
    )

    assert await store.by_word() == [
        Tally(text="tiger", right=0, wrong=1),
        Tally(text="elephant", right=2, wrong=1),
    ], "a word once, spelled as its newest mark does, newest first"


async def test_rounds_are_told_by_their_ids_newest_first(tmp_path):
    marks = await store_with(
        tmp_path,
        line(1),
        line(2, at="2026-12-16T21:41:22"),
        line(3, at="2026-12-16T21:41:32", ok=False, hint=True),
        line(1, id=f"{SESSION}-2-1", round=2, of=2, at="2026-12-16T21:46:00"),
        line(
            1,
            id="20261216T215000-777-beef-1-1",
            source="wrong",
            scope="",
            mode="en",
            at="2026-12-16T21:50:00",
            ok=False,
        ),
    )

    assert rounds_of(marks) == [
        Round(
            at=at("2026-12-16T21:50:00"),
            source="wrong",
            scope="",
            mode="en",
            of=10,
            marked=1,
            right=0,
            hinted=0,
        ),
        Round(
            at=at("2026-12-16T21:46:00"),
            source="words",
            scope="today",
            mode="zh",
            of=2,
            marked=1,
            right=1,
            hinted=0,
        ),
        Round(
            at=at("2026-12-16T21:41:12"),
            source="words",
            scope="today",
            mode="zh",
            of=10,
            marked=3,
            right=2,
            hinted=1,
        ),
    ]
    assert by_source(marks) == [
        Source(source="wrong", rounds=1, marked=1, right=0),
        Source(source="words", rounds=2, marked=4, right=3),
    ]


async def test_a_mark_whose_id_is_not_of_that_shape_is_a_round_of_its_own(tmp_path):
    marks = await store_with(tmp_path, line(id="whatever"), line(id="whatever-else"))

    assert [round_.marked for round_ in rounds_of(marks)] == [1, 1]
    assert by_source(marks) == [Source(source="words", rounds=2, marked=2, right=2)]


# The routes.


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


def as_pen(hub, path: str, body: dict | bytes | None = None):
    return asyncio.to_thread(
        call, f"{hub.http_url}{path}", body, {"Authorization": f"Bearer {TOKEN}"}
    )


async def test_the_marks_routes_ask_for_the_bearer_token(pen_door):
    for path in ("/api/dictation", "/api/dictation/export.csv"):
        status, body = await asyncio.to_thread(call, f"{pen_door.http_url}{path}")
        assert (status, json.loads(body)) == (401, {"error": "missing or wrong bearer token"}), path


async def test_the_results_route_names_every_line_it_took_and_every_one_it_refused(pen_door):
    status, body = await as_pen(
        pen_door, "/api/pen/dictation/results", {"marks": [line(1), "junk", {"text": "pear"}]}
    )

    assert status == 200
    assert json.loads(body) == {
        "ok": True,
        "taken": [named(1)],
        "rejected": [
            {"id": "", "error": "is not an object"},
            {"id": "", "error": 'needs a non-empty "id" string'},
        ],
    }, "a line without an id is still named, by an empty one"


@pytest.mark.parametrize(
    "body, error",
    [
        (b"not json", "the body is not JSON"),
        (b"{}", 'the body needs a "marks" array'),
        (b'{"marks": "oops"}', 'the body needs a "marks" array'),
        (b'{"results": 3}', 'the body needs a "marks" array'),
    ],
    ids=["not-json", "empty", "no-list", "no-list-either"],
)
async def test_a_body_that_is_no_batch_is_422_and_nothing_is_written(pen_door, body, error):
    status, answered = await as_pen(pen_door, "/api/pen/dictation/results", body)

    assert status == 422
    assert json.loads(answered) == {"error": error}
    assert not Path(pen_door.settings.dictation_path).exists()


@pytest.mark.parametrize(
    "body, place",
    [({"marks": [line(1)]}, 1), ({"results": [line(2)]}, 2), ([line(3)], 3)],
    ids=["marks", "results", "alone"],
)
async def test_the_pen_may_send_its_lines_under_either_key_or_alone(pen_door, body, place):
    status, answered = await as_pen(pen_door, "/api/pen/dictation/results", body)

    assert status == 200
    assert json.loads(answered)["taken"] == [named(place)]


async def test_the_marks_are_listed_newest_first_and_paged_like_the_words(pen_door):
    await pen_door._marks.add_many(
        [line(n, at=f"2026-12-16T21:41:{n:02d}", text=f"word{n}") for n in range(1, 56)]
    )

    status, body = await as_pen(pen_door, "/api/dictation")
    page = json.loads(body)

    assert status == 200
    assert list(page) == ["dictation", "total", "limit", "offset"], "the shape of /api/words"
    assert (page["total"], page["limit"], page["offset"]) == (55, 50, 0)
    assert [mark["text"] for mark in page["dictation"]] == [f"word{n}" for n in range(55, 5, -1)]
    assert page["dictation"][0] == {
        "id": named(55),
        "at": at("2026-12-16T21:41:55").isoformat(),
        "source": "words",
        "scope": "today",
        "mode": "zh",
        "gap": 10,
        "round": 1,
        "of": 10,
        "hint": False,
        "text": "word55",
        "ok": True,
    }

    _, body = await as_pen(pen_door, "/api/dictation?limit=5&offset=50")
    assert [mark["text"] for mark in json.loads(body)["dictation"]] == [
        f"word{n}" for n in range(5, 0, -1)
    ]
    _, body = await as_pen(pen_door, "/api/dictation?q=WORD1")
    assert [mark["text"] for mark in json.loads(body)["dictation"]] == [
        f"word{n}" for n in range(19, 9, -1)
    ] + ["word1"]
    _, body = await as_pen(pen_door, "/api/dictation?limit=soon")
    assert json.loads(body) == {"error": "limit and offset must be whole numbers"}


async def test_the_marks_download_as_csv_and_excel(pen_door):
    await pen_door._marks.add_many([line(1), line(2, ok=False, hint=True, text="tiger")])

    status, body = await as_pen(pen_door, "/api/dictation/export.csv")

    assert status == 200
    when = at("2026-12-16T21:41:12").isoformat(timespec="seconds")
    opened = list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))
    assert opened == [
        ["at", "source", "scope", "mode", "gap", "round", "of", "hint", "text", "ok"],
        [when, "words", "today", "zh", "10", "1", "10", "True", "tiger", "False"],
        [when, "words", "today", "zh", "10", "1", "10", "False", "elephant", "True"],
    ]
    status, body = await as_pen(pen_door, "/api/dictation/export.xlsx")
    assert (status, body[:2]) == (200, b"PK"), "an Excel file is a zip"


# What the review of 2026-12-17 found.


@pytest.mark.parametrize("identity", ["s-²-1", "a b", "x/y", "m\n1", "词", "x-²-1"])
async def test_an_id_of_any_shape_is_taken_as_it_came_and_its_round_never_fails(tmp_path, identity):
    """Such an id was taken, and the parent's page then failed on it: "²" passes
    isdigit and fails int. The id is still kept exactly as it came."""
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")

    batch = await store.add_many([line(1, id=identity), line(2)])

    assert batch == Batch(taken=[identity, named(2)], rejected=[], added=2)
    rounds = rounds_of(await store.recent())
    assert sorted(round_.marked for round_ in rounds) == [1, 1], "a round of its own"


@pytest.mark.parametrize("field", ["id", "text", "scope"])
async def test_a_character_that_cannot_be_written_refuses_its_line_and_not_the_batch(
    tmp_path, field
):
    """JSON may carry a lone surrogate; no file can. The write failed after the
    lines before it were judged, and the good ones got no answer."""
    store = JsonlMarkStore(tmp_path / "dictation.jsonl")
    bad = line(1, **{field: "\ud800"})

    batch = await store.add_many([bad, line(2)])

    assert batch == Batch(
        taken=[named(2)],
        rejected=[Rejected(id=bad["id"], error="has a character that cannot be written")],
        added=1,
    )
    assert [mark.id for mark in await store.recent()] == [named(2)]


async def test_a_mark_the_hub_stores_is_taken_again_though_its_book_is_gone(tmp_path):
    """The hub took a mark and its answer was lost; the parent deleted the book
    before the pen sent the line again. The mark is stored all the same."""
    books = JsonlWordBookStore(tmp_path / "wordbooks.jsonl")
    await books.put(a_book())
    store = JsonlMarkStore(tmp_path / "dictation.jsonl", books=books)
    stored = line(1, source=f"book:{A_BOOK}")
    assert (await store.add_many([stored])).added == 1
    await books.delete(A_BOOK)

    again = await store.add_many([stored, line(2, source="book:wb-000000000000")])

    assert again == Batch(
        taken=[named(1)], rejected=[Rejected(id=named(2), error=NO_SOURCE)], added=0
    )
    assert len((tmp_path / "dictation.jsonl").read_text().splitlines()) == 1


async def test_a_text_a_spreadsheet_would_run_as_a_formula_comes_as_text(pen_door):
    """A word book named =1+1, a word so spelled: the file says it as text."""
    await pen_door._marks.add_many(
        [line(1, text="=1+1"), line(2, text="+9+9"), line(3, text="-2+3"), line(4, text="@sum")]
    )

    _, body = await as_pen(pen_door, "/api/dictation/export.csv")

    opened = list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))
    assert sorted(row[8] for row in opened[1:]) == ["'+9+9", "'-2+3", "'=1+1", "'@sum"]
    _, body = await as_pen(pen_door, "/api/dictation/export.xlsx")
    sheet = load_workbook(io.BytesIO(body)).active
    cells = [row[8] for row in list(sheet.iter_rows())[1:]]
    assert sorted((cell.value, cell.data_type) for cell in cells) == [
        ("+9+9", "s"),
        ("-2+3", "s"),
        ("=1+1", "s"),
        ("@sum", "s"),
    ], "strings, not formulas"
