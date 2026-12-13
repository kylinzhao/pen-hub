"""Proves the test rig itself: the simulated pen and the fakes pass a good host and fail a bad one.

If these pass, a red or green result in tests/e2e can be trusted.
"""

import asyncio
import json

import pytest

from pen_hub.contracts import wand
from pen_hub.contracts.wand import Unknown
from sim.fake_asr import FakeASR, transcript_in, wav_for
from sim.fake_hermes import FakeHermes
from sim.pen_sim import PenSim
from tests.http import call
from tests.sim.loopback import LoopbackHost

KEY = {"Authorization": "Bearer test-key"}


@pytest.fixture
def hermes() -> FakeHermes:
    fake = FakeHermes(rules=[("几点", "现在是中午十二点。")])
    fake.start()
    yield fake
    fake.stop()


def chat(fake: FakeHermes, text: str, **extra: object) -> tuple[int, bytes]:
    body = {"model": fake.model, "messages": [{"role": "user", "content": text}], **extra}
    return call(f"{fake.base_url}/chat/completions", body, KEY)


def test_answers_in_the_openai_chat_shape_and_keeps_the_request(hermes):
    status, body = chat(hermes, "现在几点")
    assert status == 200
    assert json.loads(body)["choices"][0]["message"]["content"] == "现在是中午十二点。"
    assert hermes.requests[0]["messages"][0]["content"] == "现在几点"


def test_streams_pieces_that_add_up_to_the_answer(hermes):
    status, body = chat(hermes, "随便聊聊", stream=True)
    assert status == 200
    events = [line[6:] for line in body.decode().splitlines() if line.startswith("data: ")]
    assert events[-1] == "[DONE]"
    pieces = [json.loads(event)["choices"][0]["delta"].get("content", "") for event in events[:-1]]
    assert "".join(pieces) == hermes.default_answer


def test_serves_health_and_models(hermes):
    assert json.loads(call(f"{hermes.url}/health")[1]) == {"status": "ok"}
    models = json.loads(call(f"{hermes.base_url}/models")[1])
    assert models["data"][0]["id"] == hermes.model


def test_rejects_a_wrong_key(hermes):
    status, _ = call(
        f"{hermes.base_url}/chat/completions",
        {"model": hermes.model, "messages": [{"role": "user", "content": "hi"}]},
        {"Authorization": "Bearer wrong"},
    )
    assert status == 401
    assert hermes.requests == []


def test_can_be_made_to_fail_and_to_hang(hermes):
    hermes.mode = "error"
    assert chat(hermes, "在吗")[0] == 500
    hermes.mode = "hang"
    hermes.hang_s = 0.2
    assert chat(hermes, "在吗")[0] == 503


def test_wav_round_trip_carries_the_transcript():
    assert transcript_in(wav_for("明天买牛奶")) == "明天买牛奶"
    assert transcript_in(b"RIFF" + bytes(5000)) == ""


async def test_asr_double_is_asked_for_the_wav_the_pen_sent():
    asr = FakeASR()
    wav = wav_for("交电费")
    assert await asr.transcribe(wav) == "交电费"
    assert asr.calls == [wav]


async def test_a_good_host_is_discovered_welcomed_and_answered():
    host = LoopbackHost()
    await host.start()
    pen = PenSim()
    try:
        target = await pen.discover(port=host.udp_port)
        assert target == ("127.0.0.1", host.tcp_port)
        await pen.connect(*target)

        welcome = await pen.wait_for(lambda m: isinstance(m, wand.State))
        assert welcome.model == "loopback"
        await pen.say(wav_for("现在几点"), mode="agent_chat")

        spoken = await pen.wait_for(lambda m: isinstance(m, wand.TtsSpeak))
        assert spoken.text == "现在几点"
        assert pen.unknown() == []
    finally:
        await pen.close()
        await host.stop()


async def test_a_broken_discovery_reply_is_refused():
    host = LoopbackHost(discovery_reply={"magic": "NOT_ME", "port": 1})
    await host.start()
    try:
        assert await PenSim().discover(port=host.udp_port) is None
    finally:
        await host.stop()


async def test_a_recording_under_160ms_is_never_sent():
    host = LoopbackHost()
    await host.start()
    pen = PenSim()
    try:
        await pen.connect("127.0.0.1", host.tcp_port)
        await pen.wait_for(lambda m: isinstance(m, wand.KeyBindings))
        # One PCM byte short of the minimum: 44 header bytes + 5119.
        await pen.say(bytes(44 + wand.MIN_PCM_BYTES - 1), mode="agent_chat")
        await asyncio.sleep(0.1)
        kinds = [json.loads(raw)["type"] for raw in host.lines]
        assert "ptt_start" in kinds
        assert "ptt_audio" not in kinds
    finally:
        await pen.close()
        await host.stop()


async def test_a_host_that_leaves_the_contract_is_caught():
    host = LoopbackHost()
    host.cheat = True
    await host.start()
    pen = PenSim()
    try:
        await pen.connect("127.0.0.1", host.tcp_port)
        # Anything the stub does not recognise makes it cheat, if asked to.
        pen.send_raw(b'{"type":"unrecognised"}\n')
        caught = await pen.wait_for(lambda m: isinstance(m, Unknown))
        assert caught == Unknown(type="shout", reason="unknown type")
    finally:
        await pen.close()
        await host.stop()
