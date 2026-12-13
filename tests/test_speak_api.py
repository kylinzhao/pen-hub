import asyncio
import json

import pytest

from pen_hub.app import Hub, PenSession
from pen_hub.config import Settings
from pen_hub.contracts import wand
from pen_hub.http import HttpServer, Request
from sim.fake_asr import FakeASR
from tests.http import call

LONG_TEXT = "这是要读给笔听的一句话。" * 15


@pytest.fixture
async def api(tmp_path):
    settings = Settings(memos_path=str(tmp_path / "memos.jsonl"))
    hub = Hub(settings, asr=FakeASR(), agent=None)
    server = HttpServer(hub._router)
    await server.start("127.0.0.1", 0)
    yield f"http://127.0.0.1:{server.address[1]}/api/speak", hub
    await server.stop()


class RecordingWriter:
    def __init__(self) -> None:
        self.lines: list[bytes] = []

    def is_closing(self) -> bool:
        return False

    def write(self, data: bytes) -> None:
        self.lines.append(data)

    async def drain(self) -> None:
        return None


def stub_session(peer: tuple[str, int]) -> PenSession:
    return PenSession(writer=RecordingWriter(), peer=peer)


def spoken_from(writer: RecordingWriter) -> list[str]:
    messages = [wand.parse_host_line(line) for line in writer.lines]
    return [m.text for m in messages if isinstance(m, wand.TtsSpeak)]


def speak_request(text: str) -> Request:
    return Request(
        method="POST", path="/api/speak", headers={}, body=json.dumps({"text": text}).encode()
    )


async def test_a_read_aloud_answers_409_when_no_pen_is_connected(api):
    url, _ = api
    status, body = await asyncio.to_thread(call, url, {"text": "倒垃圾的时候记得分类。"})

    assert status == 409
    assert json.loads(body) == {"error": "no pen is connected"}


async def test_only_the_most_recently_connected_pen_hears_the_pieces(tmp_path):
    settings = Settings(memos_path=str(tmp_path / "memos.jsonl"))
    hub = Hub(settings, asr=FakeASR(), agent=None)
    earlier = stub_session(("192.168.50.20", 1))
    latest = stub_session(("192.168.50.21", 2))
    hub._admit(earlier)
    hub._admit(latest)

    response = await hub._api_speak(speak_request(LONG_TEXT))

    assert response.status == 202
    assert json.loads(response.body) == {"chunks": 2}
    assert spoken_from(latest.writer) == wand.split_for_speech(LONG_TEXT)
    assert earlier.writer.lines == []


async def test_a_pen_that_reconnects_is_the_one_that_hears(tmp_path):
    settings = Settings(memos_path=str(tmp_path / "memos.jsonl"))
    hub = Hub(settings, asr=FakeASR(), agent=None)
    first = stub_session(("192.168.50.20", 1))
    other = stub_session(("192.168.50.21", 2))
    hub._admit(first)
    hub._admit(other)
    hub._admit(first)

    await hub._api_speak(speak_request("你好。"))

    assert spoken_from(first.writer) == ["你好。"]
    assert other.writer.lines == []


async def test_a_read_aloud_waits_for_the_turn_in_flight_before_speaking(tmp_path):
    settings = Settings(memos_path=str(tmp_path / "memos.jsonl"))
    hub = Hub(settings, asr=FakeASR(), agent=None)
    pen = stub_session(("127.0.0.1", 1))
    hub._pens[pen.peer] = pen
    release = asyncio.Event()
    pen.turn_task = asyncio.create_task(release.wait())
    handler = asyncio.create_task(hub._api_speak(speak_request("你好。")))
    await asyncio.sleep(0.01)

    assert not handler.done()

    release.set()
    response = await handler

    assert response.status == 202
    assert spoken_from(pen.writer) == ["你好。"]
