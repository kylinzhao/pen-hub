"""Requirements 2 and 7 at the hub's end of the function list: the pen asks, the hub answers.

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

SHORT_PUSH = "明天记得带红领巾。"
# 23 characters: the row's title has to be cut, right after a comma.
LONG_PUSH = "从前有一座山，山里有一座庙，庙里有一个老和尚。"
LONG_PUSH_TITLE = "从前有一座山，山里有一座庙..."
LONG_PUSH_REST = "庙里有一个老和尚。"
# 204 characters, which the pen takes as two pieces.
LONG_TEXT = "这是要读给笔听的一句话。" * 17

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


async def push(hub, text: str) -> None:
    status, _ = await asyncio.to_thread(call, f"{hub.http_url}/api/speak", {"text": text})
    assert status == 202


async def post_lookups(hub, records: list[dict]) -> None:
    status, _ = await asyncio.to_thread(call, f"{hub.http_url}/api/lookups", {"lookups": records})
    assert status == 200


async def pushed_ids(hub) -> list[str]:
    _, body = await asyncio.to_thread(call, f"{hub.http_url}/api/readaloud")
    return [item["id"] for item in json.loads(body)["readalouds"]]


async def test_the_read_page_lists_what_was_pushed_and_reads_one_again_whole(hub, pen):
    await push(hub, LONG_PUSH)
    await push(hub, SHORT_PUSH)
    await pen.eventually(lambda: "".join(pen.spoken()) == LONG_PUSH + SHORT_PUSH)
    newest, older = await pushed_ids(hub)

    state = await page_after(pen, await ask(pen, "launcher:read"), "朗读")

    assert state.conversations == [
        {"id": f"read:{newest}", "title": SHORT_PUSH, "sub": ""},
        {"id": f"read:{older}", "title": LONG_PUSH_TITLE, "sub": LONG_PUSH_REST},
    ]
    assert (state.last_text, state.status) == ("第 1/1 页", "idle")
    assert state.focus, "one line of guidance"
    assert pen.unknown() == [], "the page stayed inside the contract"

    again = await page_after(pen, await ask(pen, "launcher:read:1"), "朗读")
    assert again == state, "naming the first page is the same as not naming one"

    answers = await reading_after(pen, await ask(pen, f"read:{older}"), LONG_PUSH)
    assert answers == [replace(READING, last_text=LONG_PUSH), wand.TtsSpeak(text=LONG_PUSH)]


async def test_the_read_list_pages_like_the_others(hub, pen):
    texts = [f"第{number}段。" for number in range(1, 6)]
    for text in texts:
        await push(hub, text)
    await pen.eventually(lambda: "".join(pen.spoken()) == "".join(texts))
    newest_first = await pushed_ids(hub)

    state = await page_after(pen, await ask(pen, "launcher:read"), "朗读")
    assert state.conversations == [
        {"id": f"read:{identity}", "title": title, "sub": ""}
        for identity, title in zip(
            newest_first[:4], ["第5段。", "第4段。", "第3段。", "第2段。"], strict=True
        )
    ]
    assert state.last_text == "第 1/2 页"

    state = await page_after(pen, await ask(pen, "launcher:read:2"), "朗读")
    assert state.conversations == [{"id": f"read:{newest_first[4]}", "title": "第1段。", "sub": ""}]
    assert state.last_text == "第 2/2 页"


async def test_a_long_push_is_short_on_the_screen_and_whole_in_the_ear(hub, pen):
    await push(hub, LONG_TEXT)
    await pen.eventually(lambda: "".join(pen.spoken()) == LONG_TEXT)
    (only,) = await pushed_ids(hub)

    state = await page_after(pen, await ask(pen, "launcher:read"), "朗读")

    (row,) = state.conversations
    assert row["id"] == f"read:{only}"
    assert len(row["title"]) <= 16 and len(row["sub"]) <= 28, "the screen is 320×170"
    assert LONG_TEXT.startswith(row["title"][:10]), "a row starts where the text starts"

    answers = await reading_after(pen, await ask(pen, f"read:{only}"), LONG_TEXT)
    pieces = [m.text for m in answers if isinstance(m, wand.TtsSpeak)]
    assert len(pieces) == 2
    assert all(len(piece) <= wand.PEN_SPEECH_MAX_CHARS for piece in pieces)
    assert answers[0].focus == "正在朗读"
    assert len(answers[0].last_text) <= 28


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
    [("launcher:read", "朗读"), ("launcher:words:1", "生词本"), ("launcher:history:1", "历史记录")],
)
async def test_a_list_with_nothing_in_it_says_so(hub, pen, switch_id, title):
    state = await page_after(pen, await ask(pen, switch_id), title)

    assert (state.conversations, state.last_text) == ([], NOTHING_YET)
    assert state.focus, "the guidance stays"


@pytest.mark.parametrize(
    "switch_id",
    [
        "launcher:",
        "launcher:read:1:2",
        "launcher:words:0",
        "launcher:words:next",
        "launcher:settings:1",
        # 识图朗读 is a later unit's. Its id must not be answered until then.
        "launcher:capture",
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
