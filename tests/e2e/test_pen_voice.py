"""HTTP voice endpoints for the unified single-process pen UI:
- POST /api/pen/transcribe  (WAV -> SenseVoice text)
- POST /api/pen/ask         (multi-turn question -> Hermes/GLM fallback, cut to answer_max_chars)
- POST /api/pen/voice-memo  (WAV -> SenseVoice -> MemoStore with Idempotency-Key)
"""

import asyncio
import json

from sim.fake_asr import wav_for
from tests.http import call

TOKEN = "s3cret"
KEY = {"Authorization": f"Bearer {TOKEN}"}


async def test_transcribe_hears_wav_and_rejects_empty(hub_factory):
    hub = await hub_factory(api_token=TOKEN)
    status, body = await asyncio.to_thread(
        call, f"{hub.http_url}/api/pen/transcribe", wav_for("今天天气怎么样"), KEY
    )
    empty_status, _ = await asyncio.to_thread(call, f"{hub.http_url}/api/pen/transcribe", b"", KEY)
    unauth, _ = await asyncio.to_thread(call, f"{hub.http_url}/api/pen/transcribe", wav_for("你好"))

    assert status == 200
    assert json.loads(body) == {"ok": True, "text": "今天天气怎么样"}
    assert empty_status == 422
    assert unauth == 401


async def test_ask_carries_history_cuts_to_cap_and_handles_down_brain(hub_factory, hermes):
    hub = await hub_factory(api_token=TOKEN, answer_max_chars=40)
    hermes.rules.append(("第一问", "第一答。"))
    hermes.rules.append(("第二问", "第二答。"))

    s1, b1 = await asyncio.to_thread(call, f"{hub.http_url}/api/pen/ask", {"text": "第一问"}, KEY)
    s2, b2 = await asyncio.to_thread(call, f"{hub.http_url}/api/pen/ask", {"text": "第二问"}, KEY)

    assert (s1, json.loads(b1)) == (200, {"ok": True, "text": "第一答。"})
    assert (s2, json.loads(b2)) == (200, {"ok": True, "text": "第二答。"})
    roles = [m["role"] for m in hermes.requests[-1]["messages"]]
    assert roles == ["system", "user", "assistant", "user"]

    hermes.mode = "error"
    s3, b3 = await asyncio.to_thread(call, f"{hub.http_url}/api/pen/ask", {"text": "第三问"}, KEY)
    assert s3 == 200
    data3 = json.loads(b3)
    assert data3["ok"] is False and data3["error"] == "brain_down" and data3["text"]


async def test_voice_memo_files_once_per_idempotency_key(hub_factory):
    hub = await hub_factory(api_token=TOKEN)
    headers = KEY | {"Idempotency-Key": "pen-wav-1"}
    wav = wav_for("记得带跳绳")

    s1, b1 = await asyncio.to_thread(call, f"{hub.http_url}/api/pen/voice-memo", wav, headers)
    s2, b2 = await asyncio.to_thread(call, f"{hub.http_url}/api/pen/voice-memo", wav, headers)
    _, memos_body = await asyncio.to_thread(call, f"{hub.http_url}/api/memos", None, KEY)

    assert s1 == 200 and s2 == 200
    d1, d2 = json.loads(b1), json.loads(b2)
    assert d1["ok"] is True and d1["text"] == "记得带跳绳"
    assert d1["id"] == d2["id"]
    assert len(json.loads(memos_body)["memos"]) == 1


async def test_a_memo_sent_again_after_the_hub_restarted_is_not_filed_twice(hub_factory):
    """The pen keeps a memo on itself while it is away and sends it when it is
    home; the hub may have been restarted in between."""
    hub = await hub_factory(api_token=TOKEN)
    path = hub.settings.memos_path
    headers = KEY | {"Idempotency-Key": "memo-20261216T090000"}
    wav = wav_for("记得带跳绳")
    _, first = await asyncio.to_thread(call, f"{hub.http_url}/api/pen/voice-memo", wav, headers)
    await hub.stop()

    again = await hub_factory(api_token=TOKEN, memos_path=path)
    try:
        status, second = await asyncio.to_thread(
            call, f"{again.http_url}/api/pen/voice-memo", wav, headers
        )
        _, body = await asyncio.to_thread(call, f"{again.http_url}/api/memos", None, KEY)

        assert status == 200
        assert json.loads(first)["id"] == json.loads(second)["id"] == "memo-20261216T090000"
        assert [memo["text"] for memo in json.loads(body)["memos"]] == ["记得带跳绳"]
    finally:
        await again.stop()


async def test_voice_ask_hears_the_wav_then_answers_with_history(hub_factory, hermes):
    hub = await hub_factory(api_token=TOKEN)
    hermes.rules.append(("现在几点", "现在是中午十二点。"))

    status, body = await asyncio.to_thread(
        call, f"{hub.http_url}/api/pen/voice-ask", wav_for("现在几点"), KEY
    )
    silence, silence_body = await asyncio.to_thread(
        call, f"{hub.http_url}/api/pen/voice-ask", b"", KEY
    )

    assert status == 200
    assert json.loads(body) == {"ok": True, "text": "现在是中午十二点。", "question": "现在几点"}
    assert silence == 422
    assert hermes.requests[-1]["messages"][-1]["content"] == "现在几点"
