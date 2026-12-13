"""识图朗读 at the hub: the photo is asked for on the pen's link and brought in through the door.

The wire contract carries recordings but no picture, so the pen's helper takes
the photo itself. The screen asks with `launcher:capture`: the hub opens a
`Look`, and the pen's turn shows 正在看，请拿稳. The helper asks the door for
work (`GET /api/pen/capture/wait`), is given the look's id, takes the photo and
posts it (`POST /api/pen/capture/<id>`). That settles `Look.photo`. The turn
reads it, settles `Look.text` with what it says, and has the pen say it. The
POST is answered with the same reading.

A photo that comes within `capture_timeout_s` is read. None, a late one, or
one with fewer than MIN_READ_CHARS in it ends in 没有看清，再拍一次 and its
sentence.
"""

from __future__ import annotations

import asyncio
import logging
from secrets import token_hex
from typing import TypeVar

from pen_hub.contracts import wand
from pen_hub.launcher import CAPTURE_TITLE, LOOKING_FOCUS, READ_FOCUS, UNREAD_FOCUS
from pen_hub.ports import PhotoToText
from pen_hub.turns import Sender

log = logging.getLogger(__name__)

NOT_CAPTURED = "没有拍清楚，请再拍一次"
MIN_READ_CHARS = 2

_T = TypeVar("_T")


class Look:
    """One photo the screen asked for, and what was read in it."""

    def __init__(self) -> None:
        loop = asyncio.get_running_loop()
        self.id = token_hex(6)
        self.photo: asyncio.Future[bytes] = loop.create_future()
        self.text: asyncio.Future[str] = loop.create_future()

    def arrive(self, frame: bytes) -> None:
        """The helper brought the photo."""
        _settle(self.photo, frame)

    def read(self, text: str) -> None:
        """The hub read the photo. `text` is empty when it gave up on it."""
        _settle(self.text, text)


class CaptureQueue:
    """The looks still waiting for their photo, oldest first."""

    def __init__(self) -> None:
        self._waiting: dict[str, Look] = {}
        self._opened = asyncio.Condition()

    async def open(self) -> Look:
        look = Look()
        self._waiting[look.id] = look
        async with self._opened:
            self._opened.notify_all()
        return look

    async def next(self, wait_s: float) -> Look | None:
        """The look that has waited longest, or None when none is waiting `wait_s` seconds on."""
        async with self._opened:
            try:
                async with asyncio.timeout(wait_s):
                    while not self._waiting:
                        await self._opened.wait()
            except TimeoutError:
                return None
            return next(iter(self._waiting.values()))

    def holding(self, identity: str) -> Look | None:
        """The look the helper was given, None when no photo of it is wanted any more."""
        return self._waiting.get(identity)

    def close(self, look: Look) -> None:
        """The look is over, read or not."""
        self._waiting.pop(look.id, None)


async def run_capture_turn(
    send: Sender,
    *,
    look: Look,
    reader: PhotoToText | None,
    timeout_s: float,
    max_chars: int,
) -> None:
    """Show that the hub is looking, wait `timeout_s` for the photo, then have the pen
    say up to `max_chars` of what it says, or admit that it was not captured.
    However it ends, the look is settled, so the helper's POST is always answered."""
    await send(wand.State(status="running", focus=LOOKING_FOCUS, conversation_title=CAPTURE_TITLE))
    text = ""
    try:
        photo = await asyncio.wait_for(look.photo, timeout_s)
        if reader is not None:
            text = await reader.read(photo)
    except TimeoutError:
        log.info("no photo came in %s s", timeout_s)
    except Exception:
        log.warning("photo could not be read", exc_info=True)
    finally:
        look.read(text)
    if len(text) < MIN_READ_CHARS:
        await send(wand.TtsSpeak(text=NOT_CAPTURED))
        await send(wand.State(status="idle", focus=UNREAD_FOCUS))
        return
    # The screen shows the same text the pen says, and speech never starts or ends on a space.
    text = text[:max_chars].strip()
    for piece in wand.split_for_speech(text):
        await send(wand.TtsSpeak(text=piece))
    await send(wand.State(status="idle", focus=READ_FOCUS, last_text=text))


def _settle(future: asyncio.Future[_T], value: _T) -> None:
    # A second photo of one look, or a reading after the turn was stopped, changes nothing.
    if not future.done():
        future.set_result(value)
