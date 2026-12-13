"""Requirement 6: any program can have the pen read text aloud."""

import asyncio
import json

from pen_hub.contracts import wand
from tests.http import call

TEXT = "这是要读给笔听的一句话。" * 15  # 180 characters, past what one tts_speak may carry


async def read_aloud(hub, text: str) -> tuple[int, bytes]:
    return await asyncio.to_thread(call, f"{hub.http_url}/api/speak", {"text": text})


async def test_read_aloud_reaches_the_pen_whole_and_untruncated(hub, pen):
    status, body = await read_aloud(hub, TEXT)
    assert status == 202
    assert json.loads(body) == {"chunks": 2}

    await pen.eventually(lambda: "".join(pen.spoken()) == TEXT)
    assert all(len(text) <= wand.PEN_SPEECH_MAX_CHARS for text in pen.spoken())


async def test_a_short_text_is_one_piece(hub, pen):
    _, body = await read_aloud(hub, "倒垃圾的时候记得分类。")
    assert json.loads(body) == {"chunks": 1}
    await pen.eventually(lambda: pen.spoken() == ["倒垃圾的时候记得分类。"])


async def test_read_aloud_is_declined_rather_than_mangled_when_nothing_can_be_said(hub):
    status, _ = await read_aloud(hub, "   ")
    assert status == 422
