"""HTTP translation endpoints for the pen's own 对话翻译 page (the castle tile that
used to open the factory page, which needs the home network):
- POST /api/pen/translate         ({"text", "source", "target"} in the short codes the pen sends)
- POST /api/pen/voice-translate   (WAV + ?source=&target= : heard, then interpreted)
The brain is the same one the factory translation page gets through the gateway:
Hermes first, the GLM fallback after, no tools, stateless.
"""

import asyncio
import json

from sim.fake_asr import wav_for
from tests.http import call

TOKEN = "s3cret"
KEY = {"Authorization": f"Bearer {TOKEN}"}


async def test_translate_interprets_the_text_and_names_a_bad_request(hub_factory, hermes):
    hub = await hub_factory(api_token=TOKEN)
    hermes.rules.append(("请问图书馆怎么走？", "Excuse me, how do I get to the library?"))

    status, body = await asyncio.to_thread(
        call,
        f"{hub.http_url}/api/pen/translate",
        {"text": "请问图书馆怎么走？", "source": "zh", "target": "en"},
        KEY,
    )
    no_lang, _ = await asyncio.to_thread(
        call, f"{hub.http_url}/api/pen/translate", {"text": "你好", "source": "zh"}, KEY
    )
    bad_lang, _ = await asyncio.to_thread(
        call,
        f"{hub.http_url}/api/pen/translate",
        {"text": "你好", "source": "zh", "target": "kl"},
        KEY,
    )
    unauth, _ = await asyncio.to_thread(
        call,
        f"{hub.http_url}/api/pen/translate",
        {"text": "你好", "source": "zh", "target": "en"},
    )

    assert (status, json.loads(body)) == (
        200,
        {"ok": True, "text": "Excuse me, how do I get to the library?", "error": ""},
    )
    assert no_lang == 422 and bad_lang == 422 and unauth == 401
    # The interpreter gets the sentence alone, as the factory page's interpreter does.
    assert hermes.requests[-1]["messages"][-1]["content"] == "请问图书馆怎么走？"


async def test_translate_says_so_when_the_brain_is_down(hub_factory, hermes):
    hub = await hub_factory(api_token=TOKEN)
    hermes.mode = "error"

    status, body = await asyncio.to_thread(
        call,
        f"{hub.http_url}/api/pen/translate",
        {"text": "请问图书馆怎么走？", "source": "zh", "target": "en"},
        KEY,
    )

    data = json.loads(body)
    assert status == 200 and data["ok"] is False and data["error"] == "brain_down"
    # The sentence the gateway's translation would speak in the target language.
    assert data["text"]


async def test_voice_translate_hears_the_wav_then_interprets(hub_factory, hermes):
    hub = await hub_factory(api_token=TOKEN)
    hermes.rules.append(("请问图书馆怎么走？", "Excuse me, how do I get to the library?"))
    url = f"{hub.http_url}/api/pen/voice-translate?source=zh&target=en"

    status, body = await asyncio.to_thread(call, url, wav_for("请问图书馆怎么走？"), KEY)
    silence, silence_body = await asyncio.to_thread(call, url, b"", KEY)
    quiet, quiet_body = await asyncio.to_thread(call, url, wav_for(""), KEY)

    assert (status, json.loads(body)) == (
        200,
        {
            "ok": True,
            "text": "Excuse me, how do I get to the library?",
            "heard": "请问图书馆怎么走？",
            "error": "",
        },
    )
    assert silence == 422
    assert json.loads(quiet_body) == {"ok": False, "text": "", "heard": "", "error": "no_speech"}
