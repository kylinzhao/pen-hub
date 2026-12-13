import asyncio
import json
import urllib.error
import urllib.request

import pytest

from pen_hub.app import Hub
from pen_hub.config import Settings
from pen_hub.http import HttpServer
from sim.fake_asr import FakeASR
from tests.http import call


@pytest.fixture
async def api(tmp_path):
    settings = Settings(memos_path=str(tmp_path / "memos.jsonl"))
    hub = Hub(settings, asr=FakeASR(), agent=None)
    server = HttpServer(hub._router)
    await server.start("127.0.0.1", 0)
    yield f"http://127.0.0.1:{server.address[1]}/api/memos", hub
    await server.stop()


async def get_memos(api) -> list[dict]:
    url, _ = api
    _, body = await asyncio.to_thread(call, url)
    return json.loads(body)["memos"]


def file_body(text: str) -> dict:
    return {"text": text}


def post_raw(url: str, body: bytes) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


async def test_post_answers_201_with_the_memo(api):
    url, _ = api
    status, body = await asyncio.to_thread(call, url, file_body("交电费"))

    assert status == 201
    memo = json.loads(body)
    assert memo["text"] == "交电费"
    assert memo["source"] == "api"
    assert memo["id"]
    assert memo["created_at"]
    assert await get_memos(api) == [memo]


async def test_get_lists_newest_first(api):
    url, _ = api
    await asyncio.to_thread(call, url, file_body("一"))
    await asyncio.to_thread(call, url, file_body("二"))

    assert [memo["text"] for memo in await get_memos(api)] == ["二", "一"]


@pytest.mark.parametrize(
    "body",
    [b"", b"not json", b'{"text": 3}', b'{"text": ""}', b'{"text": "   "}', b'{"other": "x"}'],
)
async def test_a_body_without_usable_text_answers_422_and_keeps_nothing(api, body):
    url, _ = api
    status, _ = await asyncio.to_thread(post_raw, url, body)

    assert status == 422
    assert await get_memos(api) == []


async def test_a_repeated_key_replays_the_memo_already_filed(api):
    url, _ = api
    headers = {"Idempotency-Key": "same-request"}
    first = await asyncio.to_thread(call, url, file_body("交电费"), headers)
    second = await asyncio.to_thread(call, url, file_body("别的字"), headers)

    assert first[0] == second[0] == 201
    assert json.loads(first[1])["id"] == json.loads(second[1])["id"]
    assert [memo["text"] for memo in await get_memos(api)] == ["交电费"]


async def test_concurrent_requests_with_one_key_file_exactly_one_memo(api):
    url, _ = api
    headers = {"Idempotency-Key": "once"}
    first, second = await asyncio.gather(
        asyncio.to_thread(call, url, file_body("交电费"), headers),
        asyncio.to_thread(call, url, file_body("交电费"), headers),
    )

    ids = {json.loads(first[1])["id"], json.loads(second[1])["id"]}
    assert first[0] == second[0] == 201
    assert len(ids) == 1
    assert len(await get_memos(api)) == 1


async def test_different_keys_file_two_memos(api):
    url, _ = api
    await asyncio.to_thread(call, url, file_body("一"), {"Idempotency-Key": "a"})
    await asyncio.to_thread(call, url, file_body("二"), {"Idempotency-Key": "b"})

    assert [memo["text"] for memo in await get_memos(api)] == ["二", "一"]


async def test_a_key_is_forgotten_when_the_hub_restarts(tmp_path):
    settings = Settings(memos_path=str(tmp_path / "memos.jsonl"))
    headers = {"Idempotency-Key": "same-request"}

    async def file_on_a_fresh_hub() -> str:
        hub = Hub(settings, asr=FakeASR(), agent=None)
        server = HttpServer(hub._router)
        await server.start("127.0.0.1", 0)
        try:
            _, body = await asyncio.to_thread(
                call,
                f"http://127.0.0.1:{server.address[1]}/api/memos",
                file_body("交电费"),
                headers,
            )
            return json.loads(body)["id"]
        finally:
            await server.stop()

    first = await file_on_a_fresh_hub()
    second = await file_on_a_fresh_hub()

    assert first != second
