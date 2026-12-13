"""Requirement 5 at the pen's end: the lookups reach the hub by the pen's own sync.

The factory app keeps every lookup in a SQLite file on the pen and sends none
of it anywhere (docs/research/n1-lookup-storage.md). `pen-scripts/sync_lookups.sh`
copies that file, has SQLite build one JSON document, and posts it once a
minute to `/api/pen/lookups` with the bearer token. It moves its cursor only
once that document is answered 200, so the door never refuses a whole batch:
a row that cannot become a record is counted and the rest go in. The backend
reads the same `/api/words` and `/api/history` as before.

`tests/fixtures/pen_lookups.json` is what that query returned on the live pen
on 2026-12-13, ten rows.
"""

import asyncio
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "pen_lookups.json"
TOKEN = "s3cret"

# The meanings the pen's dictionary has for v, the one English word with a hit
# among the ten rows.
V_MEANINGS = "abbr. 非常；对抗；n. 英语字母表中第二十二个字母(小写)"

# Each captured row as the hub keeps it: the pen's row id, the time the pen
# wrote, the kind, what was scanned, and the detail. Newest first.
CAPTURED = [
    (10, "2026-12-13 22:19:13", "word", "J4", ""),
    (9, "2026-12-13 22:19:09", "word", "wenocont天", "温科康特 天"),
    (8, "2026-12-13 22:19:04", "sentence", "ev设", "Ev setting"),
    (7, "2026-12-13 22:18:58", "sentence", "ove levce v uttach", "对北炉"),
    (6, "2026-12-13 22:18:55", "sentence", "ove levce v", V_MEANINGS),
    (5, "2026-12-13 22:18:51", "word", "ove", ""),
    (4, "2026-12-13 22:18:33", "sentence", "我和女娲过一天们", "Nuwa and I spend the day"),
    (
        3,
        "2026-12-13 22:18:25",
        "sentence",
        "生《我和女娲过一天】",
        '"I and Nuwa spend a day with you."',
    ),
    (2, "2026-12-13 22:18:17", "sentence", "雄伟的故宫》", "The majestic Forbidden City"),
    (1, "2026-12-13 22:17:11", "sentence", "糖猫词典笔", "Sugar cat dictionary pen"),
]

AT = "2026-12-14 07:30:00"

# What the app stores for a scan that got no result.
NO_RESULT = {"pen_id": 11, "at": AT, "display": "apple", "result": None}

BROKEN_ROWS = [
    pytest.param("apple", id="not-an-object"),
    pytest.param(None, id="nothing"),
    pytest.param({**NO_RESULT, "display": "  "}, id="nothing-scanned"),
    pytest.param(
        {key: value for key, value in NO_RESULT.items() if key != "display"}, id="no-display"
    ),
    pytest.param({key: value for key, value in NO_RESULT.items() if key != "at"}, id="no-time"),
    pytest.param({**NO_RESULT, "at": "yesterday"}, id="time-is-not-a-time"),
    pytest.param(
        {key: value for key, value in NO_RESULT.items() if key != "pen_id"}, id="no-row-id"
    ),
    pytest.param({**NO_RESULT, "pen_id": "11"}, id="row-id-is-not-a-number"),
    pytest.param({**NO_RESULT, "result": "apple"}, id="result-is-not-an-object"),
]

# A result of a shape the hub does not know still leaves a word in the log,
# without a detail.
ODD_RESULTS = [
    {"translation": 5, "data": "x", "type": ["sentence"]},
    {
        "data": [
            None,
            3,
            "x",
            {"content": "x"},
            {"content": [None, 3]},
            {"content": [{"usual": "x"}, {"usual": [None, 3, "n."]}]},
            {"content": [{"usual": [{"values": "apple"}, {"pos": 3, "values": [" ", ""]}]}]},
            {
                "content": [
                    {
                        "usual": [
                            {"pos": None, "values": [None, 3, {"mean": "苹果"}]},
                            {"pos": ["n."]},
                        ]
                    }
                ]
            },
        ]
    },
]

# None of these can become a record.
NO_RECORD = [
    [],
    3,
    "row",
    {},
    {"pen_id": True, "at": AT, "display": "x"},
    {"pen_id": 1.5, "at": AT, "display": "x"},
    {"pen_id": 1, "at": None, "display": "x"},
    {"pen_id": 1, "at": [AT], "display": "x"},
    {"pen_id": 1, "at": AT, "display": 5},
    {"pen_id": 1, "at": AT, "display": ["x"]},
    {"pen_id": 1, "at": AT, "display": "x", "result": []},
    {"pen_id": 2, "at": AT, "display": "x", "result": "x"},
]


@pytest.fixture
async def book(hub_factory, tmp_path):
    """A hub whose lookup log is this test's own file."""
    return await hub_factory(lookups_path=str(tmp_path / "lookups.jsonl"))


@pytest.fixture
def hub_in_shanghai():
    """The hub reads the pen's time in its own zone. The test says which zone."""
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


def captured() -> list[dict]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["lookups"]


def pen_body(rows: list) -> bytes:
    """The document as the pen's SQLite writes it: one line, no spaces."""
    return json.dumps({"lookups": rows}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def fetch(url: str, body: bytes | None = None, headers: dict | None = None) -> tuple[int, dict]:
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", **(headers or {})},
        method="GET" if body is None else "POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


async def post(hub, rows: list, headers: dict | None = None) -> tuple[int, dict]:
    return await asyncio.to_thread(
        fetch, f"{hub.http_url}/api/pen/lookups", pen_body(rows), headers
    )


async def history(hub) -> list[dict]:
    _, page = await asyncio.to_thread(fetch, f"{hub.http_url}/api/history")
    return page["history"]


async def words(hub) -> list[dict]:
    _, page = await asyncio.to_thread(fetch, f"{hub.http_url}/api/words")
    return page["words"]


def kept(pen_id: int, at: str, kind: str, text: str, detail: str) -> dict:
    return {
        "id": f"history:{pen_id}:{at}",
        "kind": kind,
        "text": text,
        "detail": detail,
        "looked_up_at": f"{at.replace(' ', 'T')}+08:00",
        "source": "stock-app",
    }


async def test_the_pens_ten_rows_arrive_as_one_body_and_become_ten_history_entries(
    book, hub_in_shanghai
):
    assert await post(book, captured()) == (200, {"added": 10, "known": 0, "skipped": 0})

    assert await history(book) == [kept(*row) for row in CAPTURED]
    assert [(word["text"], word["detail"]) for word in await words(book)] == [
        ("J4", ""),
        ("wenocont天", "温科康特 天"),
        ("ove", ""),
    ]


async def test_the_same_body_sent_again_adds_nothing(book):
    assert await post(book, captured()) == (200, {"added": 10, "known": 0, "skipped": 0})
    assert await post(book, captured()) == (200, {"added": 0, "known": 10, "skipped": 0})

    ids = [entry["id"] for entry in await history(book)]
    assert len(ids) == len(set(ids)) == 10


async def test_a_row_id_the_pen_uses_again_is_a_new_lookup(book, hub_in_shanghai):
    await post(book, captured())
    again = {"pen_id": 1, "at": AT, "display": "apple", "result": None}

    assert await post(book, [captured()[0], again]) == (200, {"added": 1, "known": 1, "skipped": 0})

    newest, older, *_ = await history(book)
    assert newest == kept(1, AT, "word", "apple", "")
    assert older["id"] == "history:10:2026-12-13 22:19:13"


@pytest.mark.parametrize("bad", BROKEN_ROWS)
async def test_one_broken_row_is_counted_and_the_good_rows_go_in(book, bad):
    body = captured()[:1] + [bad, NO_RESULT]

    assert await post(book, body) == (200, {"added": 2, "known": 0, "skipped": 1})
    assert await post(book, body) == (200, {"added": 0, "known": 2, "skipped": 1})

    assert [entry["id"] for entry in await history(book)] == [
        f"history:11:{AT}",
        "history:1:2026-12-13 22:17:11",
    ]


async def test_an_english_word_with_a_dictionary_hit_gets_its_detail_from_usual(book):
    await post(book, captured())

    (scanned,) = [
        entry for entry in await history(book) if entry["id"] == "history:6:2026-12-13 22:18:55"
    ]
    # The app's translation of that scan is the scanned text itself.
    assert (scanned["kind"], scanned["text"], scanned["detail"]) == (
        "sentence",
        "ove levce v",
        V_MEANINGS,
    )

    (row,) = [row for row in captured() if row["pen_id"] == 6]
    (entry,) = [data for data in row["result"]["data"] if data["value"] == "v"]
    alone = {
        "pen_id": 11,
        "at": AT,
        "display": "v",
        "result": {"origin": "v", "language": "en", "type": "word", "data": [entry]},
    }
    assert await post(book, [alone]) == (200, {"added": 1, "known": 0, "skipped": 0})

    (word,) = [word for word in await words(book) if word["text"] == "v"]
    assert (word["detail"], word["times"]) == (V_MEANINGS, 1)


@pytest.mark.parametrize(
    "body", [b"", b"not json", b'{"text": "apple"}', b'{"lookups": "apple"}', b"[{}]"]
)
async def test_a_body_that_is_not_a_batch_answers_422_and_writes_nothing(book, body):
    status, reply = await asyncio.to_thread(fetch, f"{book.http_url}/api/pen/lookups", body)

    assert (status, bool(reply["error"])) == (422, True)
    assert await history(book) == []


async def test_no_row_makes_the_door_refuse_the_batch(book):
    odd = [
        {"pen_id": 3 + number, "at": AT, "display": "x", "result": result}
        for number, result in enumerate(ODD_RESULTS)
    ]
    rows = [*NO_RECORD, *odd, NO_RESULT, NO_RESULT]

    assert await post(book, rows) == (200, {"added": 3, "known": 1, "skipped": 12})

    entries = await history(book)
    assert [entry["id"] for entry in entries] == [
        f"history:11:{AT}",
        f"history:4:{AT}",
        f"history:3:{AT}",
    ]
    assert {entry["detail"] for entry in entries if entry["text"] == "x"} == {""}


async def test_the_pens_door_asks_for_the_token(hub_factory):
    hub = await hub_factory(api_token=TOKEN)
    try:
        status, _ = await post(hub, [NO_RESULT])
        admitted = await post(hub, [NO_RESULT], {"Authorization": f"Bearer {TOKEN}"})

        assert status == 401
        assert admitted == (200, {"added": 1, "known": 0, "skipped": 0})
    finally:
        await hub.stop()
