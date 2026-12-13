"""Brief section 5: the hub gives Hermes one fixed session id.

Hermes' `/v1/chat/completions` is stateless. A request that carries the same
`X-Hermes-Session-Id` picks the conversation up again, where one without it
starts a new conversation. The hub sends the earlier turns with each question
either way (hermes.py).
"""

from pen_hub.contracts import wand
from sim.fake_asr import wav_for
from sim.pen_sim import PenSim

SESSION = "X-Hermes-Session-Id"


def is_spoken(message) -> bool:
    return isinstance(message, wand.TtsSpeak)


async def ask(pen, text: str) -> None:
    """Hold VOL-, say `text`, and wait until the pen has the answer."""
    await pen.say(wav_for(text), mode="agent_chat")
    await pen.wait_for(is_spoken)


async def connect(hub) -> PenSim:
    pen = PenSim()
    target = await pen.discover(port=hub.discovery_port)
    assert target is not None, "the hub did not answer discovery"
    await pen.connect(*target)
    return pen


async def test_every_chat_request_names_the_hubs_session(hub, pen, hermes):
    await ask(pen, "你好")
    await ask(pen, "我刚才说了什么")

    assert [headers.get(SESSION) for headers in hermes.headers] == [
        "pen-hub:main",
        "pen-hub:main",
    ]


async def test_a_configured_session_id_is_the_one_hermes_receives(hub_factory, hermes):
    hub = await hub_factory(hermes_session_id="pen-hub:child-one")
    pen = await connect(hub)
    try:
        await ask(pen, "你好")
    finally:
        await pen.close()

    assert hermes.headers[-1].get(SESSION) == "pen-hub:child-one"


async def test_with_no_session_id_configured_no_header_is_sent(hub_factory, hermes):
    hub = await hub_factory(hermes_session_id="")
    pen = await connect(hub)
    try:
        await ask(pen, "你好")
    finally:
        await pen.close()

    headers = hermes.headers[-1]
    assert SESSION not in headers
    assert headers["Authorization"] == f"Bearer {hermes.api_key}"


async def test_the_session_header_is_all_the_header_adds_to_the_request(hub, pen, hermes):
    await ask(pen, "你好")
    await ask(pen, "我刚才说了什么")

    headers, body = hermes.headers[-1], hermes.requests[-1]
    assert headers["Authorization"] == f"Bearer {hermes.api_key}"
    assert headers["Content-Type"] == "application/json"
    assert set(body) == {"model", "messages"}
    assert [message["role"] for message in body["messages"]] == [
        "system",
        "user",
        "assistant",
        "user",
    ]
