"""Requirement 5: the word book and the history, in the owner's backend.

The lookups happen in the pen's stock app, which cannot reach the hub. How
they leave the pen is still open (docs/brief.md N1). The door they come in
by is not: whatever carries them posts them to `/api/lookups` in batches,
idempotent by id, and the backend reads `/api/words` and `/api/history`.
"""

import asyncio
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

from tests.http import call

WORDS = [
    ("w01", "apple", "n. 苹果"),
    ("w02", "banana", "n. 香蕉"),
    ("w03", "cat", "n. 猫"),
    ("w04", "dog", "n. 狗"),
    ("w05", "egg", "n. 鸡蛋"),
    ("w06", "fish", "n. 鱼"),
    ("w07", "grape", "n. 葡萄"),
    ("w08", "hat", "n. 帽子"),
    ("w09", "ice", "n. 冰"),
    ("w10", "juice", "n. 果汁"),
]

A_SENTENCE = {
    "id": "s01",
    "kind": "sentence",
    "text": "今天天气怎么样",
    "detail": "What's the weather like today?",
    "looked_up_at": "2026-12-13T08:01:00+00:00",
    "source": "stock-app",
}

A_GOOD_RECORD = {
    "id": "x",
    "kind": "word",
    "text": "apple",
    "detail": "n. 苹果",
    "looked_up_at": "2026-12-13T08:00:00+00:00",
    "source": "stock-app",
}

BAD_RECORDS = [
    pytest.param({**A_GOOD_RECORD, "kind": "phrase"}, id="kind-is-neither"),
    pytest.param({**A_GOOD_RECORD, "text": "   "}, id="nothing-scanned"),
    pytest.param({**A_GOOD_RECORD, "id": ""}, id="no-id"),
    pytest.param({**A_GOOD_RECORD, "looked_up_at": "yesterday"}, id="time-not-iso-8601"),
    pytest.param({**A_GOOD_RECORD, "detail": 3}, id="detail-is-not-a-string"),
    pytest.param(
        {name: value for name, value in A_GOOD_RECORD.items() if name != "source"}, id="no-source"
    ),
    pytest.param("apple", id="not-an-object"),
]


def lookup(identity: str, text: str, detail: str, second: int) -> dict:
    """A record as the pen's stock app would report it: scanned at 08:00 and `second` seconds."""
    return {
        "id": identity,
        "kind": "word",
        "text": text,
        "detail": detail,
        "looked_up_at": f"2026-12-13T08:00:{second:02d}+00:00",
        "source": "stock-app",
    }


TEN_LOOKUPS = [
    lookup(identity, text, detail, second) for second, (identity, text, detail) in enumerate(WORDS)
]


@pytest.fixture
async def book(hub_factory, tmp_path):
    """A hub whose lookup log is this test's own file."""
    return await hub_factory(lookups_path=str(tmp_path / "lookups.jsonl"))


@pytest.fixture
def hub_in_shanghai():
    """The hub reads a bare time in its own zone. The test says which."""
    before = os.environ.get("TZ")
    os.environ["TZ"] = "Asia/Shanghai"
    time.tzset()
    try:
        yield
    finally:
        if before is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = before
        time.tzset()


async def post_batch(hub, records: list, headers: dict | None = None) -> tuple[int, dict]:
    status, body = await asyncio.to_thread(
        call, f"{hub.http_url}/api/lookups", {"lookups": records}, headers
    )
    return status, json.loads(body)


def post_bytes(url: str, body: bytes) -> tuple[int, dict]:
    """POST the bytes as they are, for the bodies no client of ours would send."""
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


async def get(hub, path: str, q: str | None = None) -> tuple[int, dict]:
    """GET a list. `q` is the search, sent the way a browser sends it: escaped."""
    if q is not None:
        path += "?q=" + urllib.parse.quote(q)
    status, body = await asyncio.to_thread(call, f"{hub.http_url}{path}")
    return status, json.loads(body)


async def texts_of(hub, path: str, q: str | None = None) -> list[str]:
    _, page = await get(hub, path, q)
    return [row["text"] for row in page[path.rsplit("/", 1)[-1]]]


async def test_ten_lookups_make_ten_words_and_ten_history_entries_newest_first(book):
    # Posted oldest first. Both lists must come back newest first, which is
    # the reverse of the order of the lines.
    assert await post_batch(book, TEN_LOOKUPS) == (200, {"added": 10, "known": 0})

    assert await texts_of(book, "/api/words") == [text for _, text, _ in reversed(WORDS)]
    _, page = await get(book, "/api/words")
    assert page["words"][-1] == {
        "id": "w01",
        "text": "apple",
        "detail": "n. 苹果",
        "first_seen": "2026-12-13T08:00:00+00:00",
        "last_seen": "2026-12-13T08:00:00+00:00",
        "times": 1,
    }
    assert (page["total"], page["limit"], page["offset"]) == (10, 50, 0)

    _, page = await get(book, "/api/history")
    assert page["history"] == list(reversed(TEN_LOOKUPS)), "the lookups as posted, newest first"


async def test_a_search_matches_the_text_or_the_detail_and_ignores_case(book):
    await post_batch(book, TEN_LOOKUPS + [A_SENTENCE])

    assert await texts_of(book, "/api/words", "APP") == ["apple"]
    assert await texts_of(book, "/api/words", "葡萄") == ["grape"]
    assert await texts_of(book, "/api/history", "天气") == [A_SENTENCE["text"]]
    assert await texts_of(book, "/api/history", "WEATHER") == [A_SENTENCE["text"]]
    assert await texts_of(book, "/api/words", "zzz") == []
    _, page = await get(book, "/api/words", "zzz")
    assert page["total"] == 0


async def test_limit_and_offset_page_a_list_and_total_counts_every_match(book):
    await post_batch(book, TEN_LOOKUPS)

    _, page = await get(book, "/api/history?limit=3&offset=4")
    assert [entry["id"] for entry in page["history"]] == ["w06", "w05", "w04"]
    assert (page["total"], page["limit"], page["offset"]) == (10, 3, 4)

    _, page = await get(book, "/api/history?limit=3&offset=30")
    assert (page["history"], page["total"]) == ([], 10)


@pytest.mark.parametrize(
    "query", ["limit=abc", "limit=-1", "limit=1.5", "offset=-5", "offset=soon"]
)
async def test_a_limit_or_offset_that_is_not_a_whole_number_answers_422(book, query):
    status, body = await get(book, f"/api/words?{query}")

    assert status == 422
    assert body["error"]


async def test_a_word_scanned_in_both_cases_is_one_entry_seen_twice(book):
    await post_batch(
        book, [lookup("w1", "Apple", "n. 苹果", 0), lookup("w2", "apple", "n. 苹果", 30)]
    )

    _, page = await get(book, "/api/words")
    assert page["words"] == [
        {
            "id": "w2",
            "text": "apple",
            "detail": "n. 苹果",
            "first_seen": "2026-12-13T08:00:00+00:00",
            "last_seen": "2026-12-13T08:00:30+00:00",
            "times": 2,
        }
    ]
    _, page = await get(book, "/api/history")
    assert page["total"] == 2, "the history keeps both scans"


async def test_a_scanned_sentence_is_history_and_not_a_word(book):
    await post_batch(book, [A_SENTENCE])

    _, page = await get(book, "/api/words")
    assert (page["words"], page["total"]) == ([], 0)
    _, page = await get(book, "/api/history")
    assert [entry["id"] for entry in page["history"]] == ["s01"]


async def test_a_time_without_an_offset_is_read_as_the_hubs_own_wall_clock(book, hub_in_shanghai):
    # The pen writes a lookup's time as the clock on its wall shows it, with no offset.
    bare = {**A_SENTENCE, "looked_up_at": "2026-12-13 16:01:00"}
    assert (await post_batch(book, [bare]))[0] == 200

    _, page = await get(book, "/api/history")
    assert page["history"][0]["looked_up_at"] == "2026-12-13T16:01:00+08:00"


async def test_a_batch_posted_again_adds_nothing(book):
    assert await post_batch(book, TEN_LOOKUPS) == (200, {"added": 10, "known": 0})
    assert await post_batch(book, TEN_LOOKUPS) == (200, {"added": 0, "known": 10})
    assert await post_batch(book, TEN_LOOKUPS[:3] + [A_SENTENCE]) == (200, {"added": 1, "known": 3})

    _, page = await get(book, "/api/history")
    assert page["total"] == 11


async def test_an_id_repeated_inside_one_batch_is_kept_once(book):
    twice = [lookup("w1", "apple", "n. 苹果", 0), lookup("w1", "apple", "别的意思", 5)]

    assert await post_batch(book, twice) == (200, {"added": 1, "known": 1})
    assert await texts_of(book, "/api/words") == ["apple"]


async def test_an_empty_batch_adds_nothing_and_is_not_a_refusal(book):
    assert await post_batch(book, []) == (200, {"added": 0, "known": 0})


@pytest.mark.parametrize("bad", BAD_RECORDS)
async def test_one_bad_record_refuses_the_whole_batch_and_writes_nothing(book, bad):
    status, body = await post_batch(book, TEN_LOOKUPS[:1] + [bad])

    assert status == 422
    assert body["error"].startswith("lookups[1]"), "the refusal names the record at fault"
    _, page = await get(book, "/api/history")
    assert page["total"] == 0


@pytest.mark.parametrize(
    "body", [b"", b"not json", b'{"text": "apple"}', b'{"lookups": "apple"}', b"[{}]"]
)
async def test_a_body_that_is_not_a_batch_answers_422(book, body):
    status, _ = await asyncio.to_thread(post_bytes, f"{book.http_url}/api/lookups", body)

    assert status == 422


async def test_the_lookups_survive_a_restart(hub_factory, tmp_path):
    path = str(tmp_path / "lookups.jsonl")
    hub = await hub_factory(lookups_path=path)
    await post_batch(hub, TEN_LOOKUPS)
    await hub.stop()

    again = await hub_factory(lookups_path=path)
    try:
        assert await post_batch(again, TEN_LOOKUPS) == (200, {"added": 0, "known": 10})
        _, page = await get(again, "/api/words")
        assert page["total"] == 10
    finally:
        await again.stop()


@pytest.mark.parametrize(
    "method, path", [("GET", "/api/words"), ("GET", "/api/history"), ("POST", "/api/lookups")]
)
async def test_the_record_doors_ask_for_the_token(hub_factory, method, path):
    hub = await hub_factory(api_token="s3cret")
    try:
        url = f"{hub.http_url}{path}"
        body = {"lookups": []} if method == "POST" else None
        anonymous = await asyncio.to_thread(call, url, body)
        presented = await asyncio.to_thread(call, url, body, {"Authorization": "Bearer s3cret"})
        assert (anonymous[0], presented[0]) == (401, 200)
    finally:
        await hub.stop()
