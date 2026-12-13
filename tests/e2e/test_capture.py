"""Requirement R10, the hub's half: the pen asks for a photo, the helper brings one, and the
pen reads the line.

Brief section 3: the child taps 识图朗读 with the tip on a line of printed
text, and the pen reads that line. The pen's half is elsewhere: the capture
page in pen-ui/Main.qml, and the helper in pen-scripts/capture_helper.sh. Here
the helper's part is played against the hub's door: a long poll for work, then
one photo posted. How much of a real line the camera sees is N8, which waits
for the owner and the real pen.
"""

import asyncio
import json
import re
import sys
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace

import pytest

from pen_hub.config import Settings
from pen_hub.contracts import wand
from pen_hub.launcher import CAPTURE_TITLE, LOOKING_FOCUS, READ_FOCUS, UNREAD_FOCUS
from sim.fake_asr import FakeASR, wav_for
from sim.pen_sim import PenSim
from tests.http import call

TOKEN = "s3cret"
KEY = {"Authorization": f"Bearer {TOKEN}"}

LOOKING = wand.State(status="running", conversation_title=CAPTURE_TITLE, focus=LOOKING_FOCUS)
READ = wand.State(status="idle", focus=READ_FOCUS)
UNREAD = wand.State(status="idle", focus=UNREAD_FOCUS)
GAVE_UP = wand.TtsSpeak(text="没有拍清楚，请再拍一次")
BUSY = "我还在想，请稍等。"

LINE = "小猫在花园里追蝴蝶。The quick brown fox"
NO_LONGER_WANTED = {"error": "that capture is no longer wanted"}


class Reads:
    """A stand-in for the recogniser: every photo reads as `text`, and the photos are kept."""

    def __init__(self, text: str = "") -> None:
        self.text = text
        self.photos: list[bytes] = []

    async def read(self, frame: bytes) -> str:
        self.photos.append(frame)
        return self.text


def rig_settings(hermes, memos_path: str, **overrides: object) -> Settings:
    """The settings the shared rig starts hubs with: loopback, free ports, a 3 s Hermes."""
    return Settings(
        **{
            "bind_host": "127.0.0.1",
            "tcp_port": 0,
            "discovery_udp_port": 0,
            "http_port": 0,
            "hermes_base_url": hermes.base_url,
            "hermes_api_key": hermes.api_key,
            "hermes_timeout_s": 3.0,
            "memos_path": memos_path,
            **overrides,
        }
    )


@pytest.fixture
async def make_hub(hub_app, hermes, tmp_path) -> AsyncIterator:
    """Builds hubs as the shared rig does, each with its own stand-in recogniser."""
    started = []

    async def start(**overrides: object) -> tuple[object, Reads]:
        reader = Reads()
        settings = rig_settings(hermes, str(tmp_path / f"memos-{len(started)}.jsonl"), **overrides)
        hub = await hub_app.Hub.start(settings, asr=FakeASR(), reader=reader)
        started.append(hub)
        return hub, reader

    yield start
    for hub in started:
        await hub.stop()


@asynccontextmanager
async def a_pen_on(hub) -> AsyncIterator[PenSim]:
    pen = PenSim()
    target = await pen.discover(port=hub.discovery_port)
    assert target is not None, "the hub did not answer discovery"
    await pen.connect(*target)
    try:
        yield pen
    finally:
        await pen.close()


async def press(pen: PenSim) -> int:
    """拍一张，读给我听, sent the way the daemon forwards it (main.rs:1701-1705).
    Answers where the hub's answer starts."""
    await pen.eventually(lambda: any(isinstance(m, wand.State) for m in pen.received))
    first = len(pen.received)
    pen.send_raw(
        json.dumps(
            {"type": "switch_conversation", "id": "launcher:capture", "title": CAPTURE_TITLE},
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()
        + b"\n"
    )
    return first


async def settle() -> None:
    """Let the rest of what the hub sent for one press arrive."""
    await asyncio.sleep(0.1)


async def work(hub, headers: dict | None = None) -> str | None:
    """The helper's long poll: the id of the capture to photograph, or None when none is wanted."""
    status, body = await asyncio.to_thread(
        call, f"{hub.http_url}/api/pen/capture/wait", headers=headers
    )
    assert status in (200, 204), body
    return json.loads(body)["id"] if status == 200 else None


async def bring(hub, identity: str, frame: bytes, headers: dict | None = None) -> tuple:
    """The helper's POST of one frame: the status and the JSON body."""
    status, body = await asyncio.to_thread(
        call, f"{hub.http_url}/api/pen/capture/{identity}", frame, headers=headers
    )
    return status, json.loads(body)


def is_idle(message) -> bool:
    return isinstance(message, wand.State) and message.status == "idle"


async def what_came_for(pen: PenSim, first: int) -> list:
    """Everything the hub sent for one press, once its end state has arrived."""
    await pen.eventually(lambda: any(is_idle(m) for m in pen.received[first:]))
    await settle()
    return pen.received[first:]


async def test_the_helper_is_given_work_only_once_the_screen_has_asked(make_hub):
    hub, _ = await make_hub(capture_wait_s=1, capture_timeout_s=1)
    assert await work(hub) is None, "no pen on the line, so nothing is wanted"

    async with a_pen_on(hub) as pen:
        assert await work(hub) is None, "a pen on the line, but the button not pressed"
        first = await press(pen)

        await settle()
        assert pen.received[first:] == [LOOKING], "the screen is told to hold the pen steady"
        identity = await work(hub)
        assert identity is not None and re.fullmatch(r"[0-9a-f]{8,32}", identity)
        assert await what_came_for(pen, first) == [LOOKING, GAVE_UP, UNREAD]


async def test_a_photo_with_a_line_in_it_is_read_out_and_shown(make_hub, camera_frame):
    hub, reads = await make_hub()
    reads.text = LINE

    async with a_pen_on(hub) as pen:
        first = await press(pen)
        identity = await work(hub)

        assert await bring(hub, identity, camera_frame) == (200, {"ok": True, "chars": len(LINE)})
        sent = await what_came_for(pen, first)

    assert sent == [LOOKING, wand.TtsSpeak(text=LINE), replace(READ, last_text=LINE)]
    assert reads.photos == [camera_frame], "the photo reached the recogniser as it was posted"
    assert pen.unknown() == [], "the capture stayed inside the contract"


@pytest.mark.parametrize("read", ["", "猫"])
async def test_a_photo_with_less_than_two_characters_in_it_is_a_failure(
    make_hub, camera_frame, read
):
    hub, reads = await make_hub()
    reads.text = read

    async with a_pen_on(hub) as pen:
        first = await press(pen)

        assert await bring(hub, await work(hub), camera_frame) == (
            200,
            {"ok": True, "chars": len(read)},
        )
        assert await what_came_for(pen, first) == [LOOKING, GAVE_UP, UNREAD]


async def test_no_photo_ends_in_the_failure_line_and_its_sentence_at_the_timeout(make_hub):
    hub, _ = await make_hub(capture_timeout_s=1)

    async with a_pen_on(hub) as pen:
        started = time.monotonic()
        first = await press(pen)

        sent = await what_came_for(pen, first)
        waited = time.monotonic() - started

    assert 1.0 <= waited < 3.0, "neither before the timeout nor long after it"
    assert sent == [LOOKING, GAVE_UP, UNREAD]


async def test_a_photo_that_no_capture_is_waiting_for_is_refused(make_hub, camera_frame):
    hub, reads = await make_hub(capture_timeout_s=1)
    reads.text = LINE
    assert await bring(hub, "nobody", camera_frame) == (410, NO_LONGER_WANTED)

    async with a_pen_on(hub) as pen:
        first = await press(pen)
        identity = await work(hub)
        assert await what_came_for(pen, first) == [LOOKING, GAVE_UP, UNREAD]

        assert await bring(hub, identity, camera_frame) == (410, NO_LONGER_WANTED)
    assert reads.photos == [], "a photo that came after the capture was given up on is not read"


async def test_a_frame_that_is_not_whole_is_refused_and_the_capture_stays_open(
    make_hub, camera_frame
):
    hub, reads = await make_hub()
    reads.text = LINE

    async with a_pen_on(hub) as pen:
        first = await press(pen)
        identity = await work(hub)

        status, body = await bring(hub, identity, camera_frame[:-1])
        assert (status, body["error"]) == (
            422,
            "a photo is one NV12 frame of 640 by 480, 460800 bytes",
        )
        assert await bring(hub, identity, camera_frame) == (200, {"ok": True, "chars": len(LINE)})
        assert await what_came_for(pen, first) == [
            LOOKING,
            wand.TtsSpeak(text=LINE),
            replace(READ, last_text=LINE),
        ]


async def test_what_is_read_is_cut_to_capture_max_chars(make_hub, camera_frame):
    hub, reads = await make_hub(capture_max_chars=20)
    reads.text = LINE

    async with a_pen_on(hub) as pen:
        first = await press(pen)

        assert await bring(hub, await work(hub), camera_frame) == (
            200,
            {"ok": True, "chars": len(LINE)},
        )
        cut = LINE[:20].strip()
        assert await what_came_for(pen, first) == [
            LOOKING,
            wand.TtsSpeak(text=cut),
            replace(READ, last_text=cut),
        ]


async def test_a_reading_longer_than_one_speech_is_sent_in_pieces(make_hub, camera_frame):
    sentence = "小猫在花园里追蝴蝶。"
    hub, reads = await make_hub(capture_max_chars=150)
    reads.text = sentence * 15

    async with a_pen_on(hub) as pen:
        first = await press(pen)

        assert await bring(hub, await work(hub), camera_frame) == (200, {"ok": True, "chars": 150})
        assert await what_came_for(pen, first) == [
            LOOKING,
            wand.TtsSpeak(text=sentence * 14),
            wand.TtsSpeak(text=sentence),
            replace(READ, last_text=sentence * 15),
        ]


async def test_the_helpers_door_asks_for_the_token(make_hub, camera_frame):
    hub, _ = await make_hub(api_token=TOKEN, capture_wait_s=1)
    url = hub.http_url

    assert (await asyncio.to_thread(call, f"{url}/api/pen/capture/wait"))[0] == 401
    assert (await asyncio.to_thread(call, f"{url}/api/pen/capture/nobody", camera_frame))[0] == 401
    assert await work(hub, KEY) is None, "with the token the poll is answered"
    assert await bring(hub, "nobody", camera_frame, KEY) == (410, NO_LONGER_WANTED)


async def test_a_capture_asked_for_while_the_pen_is_thinking_is_refused_not_queued(
    make_hub, hermes, camera_frame
):
    hub, reads = await make_hub(capture_wait_s=1)
    reads.text = LINE
    hermes.think_s = 1.0

    async with a_pen_on(hub) as pen:
        await pen.say(wav_for("现在几点"), mode="agent_chat")
        await pen.eventually(
            lambda: any(isinstance(m, wand.State) and m.status == "running" for m in pen.received)
        )
        first = await press(pen)

        await settle()
        assert pen.received[first:] == [wand.TtsSpeak(text=BUSY)]
        assert await work(hub) is None, "no capture was opened over the thinking"
        await pen.eventually(lambda: is_idle(pen.received[-1]))
    assert reads.photos == []


async def test_the_systems_own_recognition_reads_the_camera_frame(hub, pen, camera_frame):
    """The same journey with the recogniser a started hub really has, macOS Vision,
    on the one frame the checks have."""
    pytest.importorskip("pen_hub.vision", reason="macOS Vision is not installed here")

    first = await press(pen)
    status, body = await bring(hub, await work(hub), camera_frame)
    assert (status, body["ok"]) == (200, True)
    assert body["chars"] >= len(LINE)

    sent = await what_came_for(pen, first)
    (spoken, *more) = [m.text for m in sent if isinstance(m, wand.TtsSpeak)]

    assert not more and re.sub(r"(?<=[\u3000-\u9fff]) ", "", spoken) == LINE
    assert sent == [LOOKING, wand.TtsSpeak(text=spoken), replace(READ, last_text=spoken)]


async def test_a_hub_on_a_machine_without_vision_still_says_the_photo_was_not_captured(
    hub_app, hermes, tmp_path, monkeypatch, camera_frame
):
    monkeypatch.setitem(sys.modules, "pen_hub.vision", None)
    hub = await hub_app.Hub.start(
        rig_settings(hermes, str(tmp_path / "nowhere.jsonl")), asr=FakeASR()
    )
    try:
        async with a_pen_on(hub) as pen:
            first = await press(pen)

            assert await bring(hub, await work(hub), camera_frame) == (
                200,
                {"ok": True, "chars": 0},
            )
            assert await what_came_for(pen, first) == [LOOKING, GAVE_UP, UNREAD]
    finally:
        await hub.stop()
