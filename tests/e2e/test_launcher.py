"""Requirement 2 at the hub's end of the function list: the pen asks, the hub answers.

The list is a QML file on the pen, built elsewhere. It reaches the hub
through one action, `switch_conversation {id, title}`, which the pen daemon
forwards verbatim (main.rs:1698-1711). The hub answers a page with the one
`state` that puts it on the screen, and a request for one entry with the
speech that reads it.
"""

import asyncio
import json
from dataclasses import replace

import pytest

from pen_hub.contracts import wand
from sim.fake_asr import wav_for
from tests.http import call

BUSY = "我还在想，请稍等。"
NOTHING_YET = "还没有记录"
READING = wand.State(status="idle", focus="正在朗读")

LONG_DETAIL = "n. 一种生长在热带的水果，外皮黄色，果肉香甜，可以生吃。"

A_SENTENCE = {
    "id": "s1",
    "kind": "sentence",
    "text": "今天天气怎么样",
    "detail": "What's the weather like today?",
    "looked_up_at": "2026-12-13T08:00:30+00:00",
    "source": "stock-app",
}

SIX_WORDS = [
    ("w1", "fish", ""),
    ("w2", "grape", "n. 葡萄"),
    ("w3", "hat", "n. 帽子"),
    ("w4", "ice", "n. 冰"),
    ("w5", "juice", "n. 果汁"),
    ("w6", "banana", LONG_DETAIL),
]


def scanned(identity: str, text: str, detail: str, second: int) -> dict:
    """A word the pen's stock app looked up at 08:00 and `second` seconds."""
    return {
        "id": identity,
        "kind": "word",
        "text": text,
        "detail": detail,
        "looked_up_at": f"2026-12-13T08:00:{second:02d}+00:00",
        "source": "stock-app",
    }


def switch_line(switch_id: str) -> bytes:
    return (
        json.dumps(
            {"type": "switch_conversation", "id": switch_id, "title": ""},
            separators=(",", ":"),
        ).encode()
        + b"\n"
    )


def spoken_after(messages: list) -> str:
    return "".join(m.text for m in messages if isinstance(m, wand.TtsSpeak))


async def settle() -> None:
    """Let anything else the hub sent for one request arrive."""
    await asyncio.sleep(0.1)


async def ask(pen, switch_id: str) -> int:
    """Send the action the way the daemon forwards it (main.rs:1701-1705).

    Answers where the hub's reply starts, after the welcome has been counted.
    """
    await pen.eventually(lambda: any(isinstance(m, wand.State) for m in pen.received))
    first = len(pen.received)
    pen.send_raw(switch_line(switch_id))
    return first


async def page_after(pen, first: int, title: str) -> wand.State:
    """Wait for the page the hub answers, having checked that the page is all it sent."""
    await pen.eventually(
        lambda: [
            m
            for m in pen.received[first:]
            if isinstance(m, wand.State) and m.conversation_title == title
        ]
    )
    await settle()
    answers = pen.received[first:]
    assert len(answers) == 1, "one page is one state, and nothing is spoken for it"
    return answers[0]


async def reading_after(pen, first: int, text: str) -> list:
    """Wait until the pen has been given all of `text`, and return all the hub sent for it."""
    await pen.eventually(lambda: spoken_after(pen.received[first:]) == text)
    await settle()
    return pen.received[first:]


async def post_lookups(hub, records: list[dict]) -> None:
    status, _ = await asyncio.to_thread(call, f"{hub.http_url}/api/lookups", {"lookups": records})
    assert status == 200


async def test_the_word_book_is_four_rows_a_page_with_the_newest_first(hub, pen):
    await post_lookups(
        hub,
        [
            scanned(identity, text, detail, second)
            for second, (identity, text, detail) in enumerate(SIX_WORDS)
        ],
    )

    state = await page_after(pen, await ask(pen, "launcher:words"), "生词本")

    first, *rest = state.conversations
    assert rest == [
        {"id": "word:w5", "title": "juice", "sub": "n. 果汁"},
        {"id": "word:w4", "title": "ice", "sub": "n. 冰"},
        {"id": "word:w3", "title": "hat", "sub": "n. 帽子"},
    ]
    assert (first["id"], first["title"]) == ("word:w6", "banana")
    assert len(first["sub"]) <= 28 and first["sub"].endswith("...")
    assert LONG_DETAIL.startswith(first["sub"][:-3]), "a long meaning is cut, not dropped"
    assert state.last_text == "第 1/2 页"

    state = await page_after(pen, await ask(pen, "launcher:words:2"), "生词本")
    assert state.conversations == [
        {"id": "word:w2", "title": "grape", "sub": "n. 葡萄"},
        {"id": "word:w1", "title": "fish", "sub": ""},
    ]
    assert state.last_text == "第 2/2 页"

    state = await page_after(pen, await ask(pen, "launcher:words:9"), "生词本")
    assert state.last_text == "第 2/2 页", "a page past the last one shows the last"


async def test_a_word_is_read_for_its_meaning_or_as_the_word_when_it_has_none(hub, pen):
    await post_lookups(hub, [scanned("w1", "fish", "", 0), scanned("w2", "apple", "n. 苹果", 1)])

    answers = await reading_after(pen, await ask(pen, "word:w2"), "n. 苹果")
    assert answers == [replace(READING, last_text="n. 苹果"), wand.TtsSpeak(text="n. 苹果")]

    answers = await reading_after(pen, await ask(pen, "word:w1"), "fish")
    assert answers == [replace(READING, last_text="fish"), wand.TtsSpeak(text="fish")]


async def test_the_history_page_lists_every_lookup_and_reads_what_was_scanned(hub, pen):
    await post_lookups(hub, [scanned("w1", "apple", "n. 苹果", 0), A_SENTENCE])

    state = await page_after(pen, await ask(pen, "launcher:history:1"), "历史记录")

    assert state.conversations == [
        {"id": "history:s1", "title": "今天天气怎么样", "sub": "What's the weather like..."},
        {"id": "history:w1", "title": "apple", "sub": "n. 苹果"},
    ], "an English line is cut after a word"
    assert state.last_text == "第 1/1 页"

    answers = await reading_after(pen, await ask(pen, "history:s1"), "今天天气怎么样")
    assert spoken_after(answers) == "今天天气怎么样"
    answers = await reading_after(pen, await ask(pen, "history:w1"), "apple")
    assert spoken_after(answers) == "apple", "a word in the history is read as what was scanned"


@pytest.mark.parametrize(
    "switch_id, title",
    [("launcher:words:1", "生词本"), ("launcher:history:1", "历史记录")],
)
async def test_a_list_with_nothing_in_it_says_so(hub, pen, switch_id, title):
    state = await page_after(pen, await ask(pen, switch_id), title)

    assert (state.conversations, state.last_text) == ([], NOTHING_YET)
    assert state.focus, "the guidance stays"


@pytest.mark.parametrize(
    "switch_id",
    [
        "launcher:",
        "launcher:words:1:2",
        "launcher:words:0",
        "launcher:words:next",
        "launcher:settings:1",
        "read:",
        "read:nobody",
        "word:nobody",
        "history:nobody",
        "settings",
        "",
    ],
)
async def test_an_id_that_names_nothing_the_hub_knows_is_ignored(hub, pen, switch_id):
    first = await ask(pen, switch_id)
    await asyncio.sleep(0.2)

    assert pen.received[first:] == [], "nothing is shown and nothing is said"


async def test_an_entry_asked_for_while_the_pen_is_thinking_is_refused_not_queued(hub, pen, hermes):
    await post_lookups(hub, [scanned("w1", "apple", "n. 苹果", 0)])
    hermes.think_s = 1.0
    await pen.say(wav_for("现在几点"), mode="agent_chat")
    await pen.wait_for(lambda m: isinstance(m, wand.State) and m.status == "running")
    first = await ask(pen, "word:w1")

    refusal = await pen.wait_for(lambda m: isinstance(m, wand.TtsSpeak), timeout=0.8)
    assert refusal.text == BUSY

    await pen.wait_for(lambda m: isinstance(m, wand.State) and m.status == "idle")
    await settle()
    assert "n. 苹果" not in spoken_after(pen.received[first:]), "the reading was not queued"
