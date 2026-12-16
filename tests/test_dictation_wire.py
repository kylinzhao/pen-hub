"""The helper against the hub itself. The tests of `dict_once.sh` alone answer
its routes from a stand-in; here the real `Hub` serves `/api/words`,
`/api/pen/wordbooks`, `/api/pen/dictation/results` and `/api/dictation`, and
the real helper reads them and writes to them. What the two sides agree on is
the wire of docs/research/dictation.md, sections 4 and 5."""

import asyncio
import json
import threading
from contextlib import contextmanager
from datetime import datetime

import pytest

from pen_hub.app import Hub
from pen_hub.config import Settings
from pen_hub.http import HttpServer
from pen_hub.records import Lookup
from pen_hub.wordbooks import Entry, WordBook
from sim.fake_asr import FakeASR
from tests.http import call
from tests.test_dict_once import (
    BOOK,
    LOOKUPS,
    TOKEN,
    Pen,
    cursor,
    stubs,  # noqa: F401 (the helper's stubs are a fixture here too)
)

AUTH = {"Authorization": f"Bearer {TOKEN}"}
FIELDS = ("source", "scope", "mode", "gap", "round", "of", "hint", "text", "ok")


def scan(ident: str, text: str, at: datetime, detail: str = "", kind: str = "word") -> Lookup:
    return Lookup(id=ident, kind=kind, text=text, detail=detail, looked_up_at=at, source="pen")


# What the pen sent the hub while it was out: a word twice, a word, a failed
# scan the hub keeps, and a sentence, which is no word.
SCANS = [
    scan("s1", "elephant", datetime(2026, 12, 15, 10, 0), "n. 大象；象"),
    scan("s2", "elephant", datetime(2026, 12, 15, 11, 0), "n. 大象；象"),
    scan("s3", "apple", datetime(2026, 12, 15, 9, 0), "n. 苹果"),
    scan("s4", "GHe", datetime(2026, 12, 15, 8, 30)),
    scan("s5", "How are you", datetime(2026, 12, 15, 9, 30), "你好吗", kind="sentence"),
]
GRADE4 = WordBook(
    id=BOOK,
    name="四年级上",
    updated=datetime(2026, 12, 15, 20, 0),
    entries=(
        Entry(text="elephant", hint="大象"),
        Entry(text="Monday", hint="星期一"),
        Entry(text="xylophone", hint=""),
    ),
)


@contextmanager
def the_hub(root):
    """The real hub on a port of its own, its loop in a thread: the helper is
    run as a process, so the test itself is not async."""
    settings = Settings(
        lookups_path=str(root / "lookups.jsonl"),
        wordbooks_path=str(root / "wordbooks.jsonl"),
        dictation_path=str(root / "dictation.jsonl"),
        api_token=TOKEN,
    )
    hub = Hub(settings, asr=FakeASR(), agent=None)
    server = HttpServer(hub._router)
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    try:
        asyncio.run_coroutine_threadsafe(server.start("127.0.0.1", 0), loop).result(10)
        yield hub, loop, f"http://127.0.0.1:{server.address[1]}"
    finally:
        asyncio.run_coroutine_threadsafe(server.stop(), loop).result(10)
        loop.call_soon_threadsafe(loop.stop)
        thread.join(5)
        loop.close()


def give(hub, loop, scans: list[Lookup], books: list[WordBook]) -> None:
    """What the pen's scans and the owner's import left on the hub."""
    asyncio.run_coroutine_threadsafe(hub._lookups.add_many(scans), loop).result(10)
    for book in books:
        asyncio.run_coroutine_threadsafe(hub._wordbooks.put(book), loop).result(10)


def marks_on(url: str) -> dict[str, dict]:
    """The hub's marks, by id, as its API gives them to the owner."""
    status, body = call(f"{url}/api/dictation", headers=AUTH)
    assert status == 200, body
    return {mark["id"]: mark for mark in json.loads(body)["dictation"]}


def refused(pen: Pen) -> list[dict]:
    path = pen.dict / "results-bad.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    return [json.loads(line) for line in lines]


@pytest.fixture
def home(tmp_path, request, flock_cmd):
    """The pen at home with the real hub, after one sync: its own last lookups,
    the hub's scans and a word book of the hub's on it."""
    stubs_dir = request.getfixturevalue("stubs")
    with the_hub(tmp_path / "hub") as (hub, loop, url):
        give(hub, loop, SCANS, [GRADE4])
        root = tmp_path / "pen"
        root.mkdir()
        pen = Pen(root, stubs_dir, flock_cmd, url)
        pen.dictionary()
        pen.lookups(LOOKUPS)
        pen.at_home()
        pen.sync()
        yield pen, url
        pen.settle()


def test_the_sync_reads_the_words_and_the_books_as_the_hub_writes_them(home):
    pen, _ = home
    assert (pen.state()["sync"], pen.state()["step"]) == ("done", 5)

    rows = {row[0]: row for row in pen.tsv("words.tsv")}
    # A word the pen scanned twice is one row, with its newest time and its count.
    assert rows["elephant"] == ("elephant", "2026-12-15 11:00:00", "2", "n. 大象；象")
    assert rows["apple"] == ("apple", "2026-12-15 09:00:00", "1", "n. 苹果")
    assert "How are you" not in rows, "a sentence is in no word book"

    assert pen.sources()["books"] == [
        {
            "id": BOOK,
            "name": "四年级上",
            "updated": "2026-12-15T20:00:00",
            "count": 3,
            "wrong": 0,
        }
    ]
    words = pen.sources()["words"]
    # Today: elephant, apple and Monday, the pen's own lookup at 23:59:30. GHe is
    # in both books and in no dictionary, so it is passed over.
    assert (words["today"], words["all"]) == (3, 4)


def test_the_marks_of_a_round_are_taken_by_the_hub_once_and_a_refused_line_is_kept(home):
    pen, url = home
    reply = pen.open(source=f"book:{BOOK}", scope="")
    heard = {}
    while reply["phase"] == "reading":
        heard[reply["text"]] = reply["zh"]
        reply = pen.next(reply["pos"])
    assert reply["phase"] == "marking"
    # The parent's Chinese first, the factory dictionary's where the book has none.
    assert heard == {"elephant": "大象", "Monday": "星期一", "xylophone": "木琴"}

    pen.mark(0, True)
    pen.mark(1, False)
    assert pen.mark(2, True)["phase"] == "done"
    lines = pen.results()
    assert [(line["source"], line["scope"], line["text"], line["ok"]) for line in lines] == [
        (f"book:{BOOK}", "", "elephant", True),
        (f"book:{BOOK}", "", "Monday", False),
        (f"book:{BOOK}", "", "xylophone", True),
    ]
    pen.sync()
    on_hub = marks_on(url)
    assert sorted(on_hub) == sorted(line["id"] for line in lines)
    for line in lines:
        mark = on_hub[line["id"]]
        assert {key: mark[key] for key in FIELDS} == {key: line[key] for key in FIELDS}
        assert mark["at"].replace("T", " ")[:19] == line["at"].replace("T", " ")[:19]
    assert cursor(pen) == "3"

    # The wrong word is a source of its own on the pen.
    assert pen.sources()["wrong"] == 1
    pen.open(source="wrong")
    assert pen.heads() == ["Monday"]
    pen.call("close")

    # The same lines a second time are taken again, and nothing is doubled.
    (pen.dict / "results.cursor").write_text("0", encoding="utf-8")
    pen.sync()
    assert cursor(pen) == "3"
    assert len(marks_on(url)) == 3

    # A line of a book the hub does not have is refused with the reason, which
    # the pen keeps; the cursor passes over it and it is not sent again.
    stranger = {**lines[0], "id": "20261215T235930-431-a7f3-1-9", "source": "book:wb-000000000000"}
    with (pen.dict / "results.jsonl").open("a", encoding="utf-8") as file:
        file.write(json.dumps(stranger, ensure_ascii=False) + "\n")
    pen.sync()
    assert cursor(pen) == "4"
    assert [line["id"] for line in refused(pen)] == [stranger["id"]]
    assert "source" in refused(pen)[0]["error"]
    assert (pen.state()["sent"], pen.state()["bad"]) == (0, 1), "taken, refused"
    assert len(marks_on(url)) == 3

    # A line torn as the pen died, and a line of JSON that is no mark, never
    # reach the hub: each is kept back as it is, and the cursor passes over it.
    torn = '{"id": "x-1-3", "te'
    with (pen.dict / "results.jsonl").open("a", encoding="utf-8") as file:
        file.write(torn + "\n{}\n")
    pen.sync()
    assert cursor(pen) == "6"
    assert [(line.get("line"), line["error"]) for line in refused(pen)[1:]] == [
        (torn, "not a mark"),
        ("{}", "not a mark"),
    ]
    assert len(marks_on(url)) == 3


def test_a_round_of_the_looked_up_words_is_marked_with_its_scope_on_the_hub(home):
    pen, url = home
    reply = pen.open(source="words", scope="today", mode="zh", gap=15)
    heads = []
    while reply["phase"] == "reading":
        heads.append(reply["text"])
        if len(heads) == 1:
            reply = pen.hint(reply["pos"])
        reply = pen.next(reply["pos"])
    assert heads == ["Monday", "apple", "elephant"], "the newest lookup first"
    for pos in (0, 1, 2):
        reply = pen.mark(pos, True)
    assert reply["phase"] == "done"
    pen.sync()

    on_hub = [mark for mark in marks_on(url).values() if mark["source"] == "words"]
    for mark in on_hub:
        assert (
            mark["scope"],
            mark["mode"],
            mark["gap"],
            mark["round"],
            mark["of"],
            mark["ok"],
        ) == ("today", "zh", 15, 1, 3, True)
    assert {mark["text"] for mark in on_hub} == set(heads)
    assert [mark["text"] for mark in on_hub if mark["hint"]] == [heads[0]], "the first word read"
