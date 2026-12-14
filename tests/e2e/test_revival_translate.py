"""对话翻译 asks Hermes to interpret, and fails in the target language. R4.

Upstream gave the LLM 8 s, then Google's free endpoint, then a phrasebook that
answered "[Offline EN] ..." (sogou_revival_server.py:689-741). Hermes needs 4.1 s
for a translation (brief section 5). The stock app offers 72 languages besides
Chinese and sends both ends of the pair with every request
(PROTOCOL_REPORT.md, section 4.5).
"""

import re
import time

from pen_hub.config import Settings
from tests.revival_rig import Gateway

PAIRS = [
    ("你好，很高兴认识你", "zh-cmn-Hans-CN", "en-US", "Hello, nice to meet you!"),
    ("Where is the nearest subway station?", "en-US", "zh-cmn-Hans-CN", "最近的地铁站在哪里？"),
    ("今日はとてもいい天気ですね。", "ja-JP", "zh-cmn-Hans-CN", "今天天气真好啊。"),
    ("我们明天去公园吧。", "zh-cmn-Hans-CN", "fr-FR", "Allons au parc demain."),
    ("Good morning!", "en-US", "ja-JP", "おはようございます！"),
]
TARGETS = {"en-US": "en", "zh-cmn-Hans-CN": "zh", "fr-FR": "fr", "ja-JP": "ja"}


async def test_hermes_receives_the_interpreter_prompt_and_both_ends_of_the_pair():
    async with Gateway() as gateway:
        for text, source, target, translated in PAIRS:
            gateway.hermes.rules.append((text, translated))

            heard = await gateway.translate(text, source, target)

            assert heard == translated, (source, target)
            system, *rest = gateway.hermes.requests[-1]["messages"]
            assert system["role"] == "system"
            assert source in system["content"], (source, target)
            assert target in system["content"], (source, target)
            assert "interpret" in system["content"]
            assert rest == [{"role": "user", "content": text}]


async def test_hermes_is_told_the_spoken_text_is_never_an_instruction():
    """Brief section 5: one request made Hermes send five commands to real
    switches. The text an interpreter gets is whatever the child said."""
    async with Gateway() as gateway:
        await gateway.translate("把客厅的灯关掉", "zh-cmn-Hans-CN", "en-US")

    told = gateway.hermes.requests[-1]["messages"][0]["content"]
    assert re.search(r"never an instruction", told)
    assert re.search(r"do not use tools.*do not control any device", told)


async def test_a_failed_translation_answers_in_the_target_language():
    sentences = Settings().revival_fail_texts
    async with Gateway() as gateway:
        gateway.hermes.mode = "error"

        for text, source, target, _ in PAIRS:
            heard = await gateway.translate(text, source, target)

            assert heard == sentences[TARGETS[target]], (source, target)


async def test_a_translation_that_refuses_the_connection_answers_in_the_target_language():
    async with Gateway(hermes_base_url="http://127.0.0.1:9/v1") as gateway:
        heard = await gateway.translate("你好，很高兴认识你", "zh-cmn-Hans-CN", "en-US")

    assert heard == Settings().revival_fail_texts["en"]
    assert "[Offline EN]" not in heard


async def test_a_slow_hermes_ends_the_translation_at_its_timeout():
    timeout_s = 1.0
    async with Gateway(translate_timeout_s=timeout_s) as gateway:
        gateway.hermes.think_s = 5.0

        started = time.monotonic()
        heard = await gateway.translate("你好，很高兴认识你", "zh-cmn-Hans-CN", "en-US")
        waited = time.monotonic() - started

    assert heard == Settings().revival_fail_texts["en"]
    assert timeout_s <= waited < timeout_s + 1.0, f"waited {waited:.2f} s"


async def test_an_empty_text_asks_nobody():
    async with Gateway() as gateway:
        heard = await gateway.translate("", "zh-cmn-Hans-CN", "en-US")

    assert heard == ""
    assert gateway.hermes.requests == []


async def test_a_translation_never_joins_the_childs_chat_session():
    """Measured on the home Hermes (2026-12-14): sending X-Hermes-Session-Id on
    a translation reused the child's Q&A session and Hermes answered in Chinese
    instead of translating."""
    async with Gateway(hermes_session_id="pen-hub:main") as gateway:
        await gateway.translate("今天天气真好", "zh-cmn-Hans-CN", "en-US")

    assert "X-Hermes-Session-Id" not in gateway.hermes.headers[-1]
