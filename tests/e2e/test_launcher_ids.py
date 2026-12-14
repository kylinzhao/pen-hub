"""A row of the 生词本 or 历史记录 page is read when tapped, whatever its entry's own id holds.

The pen's stock app ids a lookup by its table, its row and the time, so the id
has colons and a space in it: `history:12:2026-12-13 22:17:11`. The hub puts its
row prefix in front of that, and the screen sends the whole row id back.
"""

import asyncio
import json

from pen_hub.contracts import wand
from tests.http import call

WORD_ID = "history:12:2026-12-13 22:17:11"
SENTENCE_ID = "history:13:2026-12-13 22:19:13"

LOOKUPS = [
    {
        "id": WORD_ID,
        "kind": "word",
        "text": "banana",
        "detail": "n. 香蕉",
        "looked_up_at": "2026-12-13T22:17:11+08:00",
        "source": "stock-app",
    },
    {
        "id": SENTENCE_ID,
        "kind": "sentence",
        "text": "今天天气怎么样",
        "detail": "What's the weather like today?",
        "looked_up_at": "2026-12-13T22:19:13+08:00",
        "source": "stock-app",
    },
]


async def ask(pen, identity: str, title: str = "") -> int:
    """Send what the screen sends for a page or for a tapped row (main.rs:1701-1705).
    Answers where the hub's answer starts."""
    await pen.eventually(lambda: any(isinstance(m, wand.State) for m in pen.received))
    first = len(pen.received)
    pen.send_raw(
        json.dumps(
            {"type": "switch_conversation", "id": identity, "title": title}, separators=(",", ":")
        ).encode()
        + b"\n"
    )
    return first


async def page_after(pen, first: int, title: str) -> wand.State:
    await pen.eventually(
        lambda: [
            m
            for m in pen.received[first:]
            if isinstance(m, wand.State) and m.conversation_title == title
        ]
    )
    await asyncio.sleep(0.1)
    (page,) = pen.received[first:]
    return page


async def tapped(pen, row: dict) -> list:
    """Everything the hub sent for one tap on `row`, once the speech has arrived."""
    first = await ask(pen, row["id"], row["title"])
    await pen.eventually(lambda: any(isinstance(m, wand.TtsSpeak) for m in pen.received[first:]))
    await asyncio.sleep(0.1)
    return pen.received[first:]


async def test_a_row_whose_entry_id_holds_colons_is_read_when_tapped(hub, pen):
    status, _ = await asyncio.to_thread(call, f"{hub.http_url}/api/lookups", {"lookups": LOOKUPS})
    assert status == 200

    words = await page_after(pen, await ask(pen, "launcher:words"), "生词本")
    (row,) = words.conversations
    assert row == {"id": f"word:{WORD_ID}", "title": "banana", "sub": "n. 香蕉"}

    answers = await tapped(pen, row)

    assert answers == [
        wand.State(status="idle", focus="正在朗读", last_text="n. 香蕉"),
        wand.TtsSpeak(text="n. 香蕉"),
    ]

    history = await page_after(pen, await ask(pen, "launcher:history"), "历史记录")
    (newest, older) = history.conversations
    assert [row["id"] for row in (newest, older)] == [
        f"history:{SENTENCE_ID}",
        f"history:{WORD_ID}",
    ]
    answers = await tapped(pen, newest)
    assert [m.text for m in answers if isinstance(m, wand.TtsSpeak)] == ["今天天气怎么样"]
    assert pen.unknown() == []
