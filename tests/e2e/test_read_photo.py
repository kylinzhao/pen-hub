"""Synchronous photo-to-text endpoint for the unified on-pen 识图朗读 page.

Unlike the long-poll queue (`GET /api/pen/capture/wait` + `POST /api/pen/capture/<id>`),
the unified single-process launcher calls `POST /api/pen/read-photo` directly with one
640x480 NV12 frame and speaks the returned text through the stock app's own `ttsManager`.
"""

import asyncio
import json

from pen_hub.camera import FRAME_BYTES
from tests.e2e.test_capture import LINE, Reads, rig_settings
from tests.http import call

TOKEN = "s3cret"
KEY = {"Authorization": f"Bearer {TOKEN}"}
FRAME = bytes(FRAME_BYTES)


async def test_read_photo_returns_recognized_text(hub_app, hermes, tmp_path):
    reader = Reads(LINE)
    hub = await hub_app.Hub.start(
        rig_settings(hermes, str(tmp_path / "m.jsonl"), api_token=TOKEN),
        reader=reader,
    )
    try:
        status, body = await asyncio.to_thread(
            call, f"{hub.http_url}/api/pen/read-photo", FRAME, KEY
        )
    finally:
        await hub.stop()

    assert status == 200
    assert json.loads(body) == {"ok": True, "text": LINE}
    assert reader.photos == [FRAME]


async def test_read_photo_rejects_missing_token_and_bad_frame_size(hub_app, hermes, tmp_path):
    hub = await hub_app.Hub.start(
        rig_settings(hermes, str(tmp_path / "m.jsonl"), api_token=TOKEN),
        reader=Reads(LINE),
    )
    try:
        unauth, _ = await asyncio.to_thread(call, f"{hub.http_url}/api/pen/read-photo", FRAME)
        bad_size, _ = await asyncio.to_thread(
            call, f"{hub.http_url}/api/pen/read-photo", b"short", KEY
        )
    finally:
        await hub.stop()

    assert unauth == 401
    assert bad_size == 422


async def test_read_photo_reports_empty_when_nothing_readable(hub_app, hermes, tmp_path):
    hub = await hub_app.Hub.start(
        rig_settings(hermes, str(tmp_path / "m.jsonl"), api_token=TOKEN),
        reader=Reads(" "),
    )
    try:
        status, body = await asyncio.to_thread(
            call, f"{hub.http_url}/api/pen/read-photo", FRAME, KEY
        )
    finally:
        await hub.stop()

    assert status == 200
    assert json.loads(body) == {"ok": False, "text": "", "error": "empty"}
