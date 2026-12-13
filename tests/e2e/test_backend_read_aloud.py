"""Requirement 7, the backend's half: text pasted on the backend is read on the pen
whole, and what was pushed can be read again from the backend.

The pen's half, its 朗读 page, is checked in test_launcher.py.
"""

import asyncio
import json
from collections.abc import AsyncIterator

import pytest

from pen_hub.contracts import wand
from sim.pen_sim import PenSim
from tests.browser import BEHIND_THE_DOOR, TOKEN, get, post, shown, sign_in, table_on
from tests.http import call

SENTENCE = "春天来了，小燕子从南方飞回来了，它在屋檐下搭了一个窝。"
TWO_HUNDRED = (SENTENCE * 10)[:199] + "。"
A_SCRIPT = "<script>读不出这一段</script>"


@pytest.fixture
async def signed_in(hub_factory) -> AsyncIterator[tuple]:
    """The backend behind its passphrase, a browser let in, and the pen connected."""
    hub = await hub_factory(**BEHIND_THE_DOOR)
    pen = PenSim()
    target = await pen.discover(port=hub.discovery_port)
    assert target is not None, "the hub did not answer discovery"
    await pen.connect(*target)
    yield hub, await sign_in(hub), pen
    await pen.close()


async def pushed(hub) -> list[dict]:
    """What the pen's 朗读 page lists, newest first."""
    _, body = await asyncio.to_thread(
        call, f"{hub.http_url}/api/readaloud", None, {"Authorization": f"Bearer {TOKEN}"}
    )
    return json.loads(body)["readalouds"]


def test_the_text_pasted_is_two_hundred_characters():
    assert len(TWO_HUNDRED) == 200


async def test_two_hundred_characters_pasted_on_the_page_are_read_on_the_pen_whole(signed_in):
    _, browser, pen = signed_in

    answer = await post(browser, "/readaloud/text", text=TWO_HUNDRED)

    assert (answer.status, answer.location) == (303, "/readaloud?result=sent")
    await pen.eventually(lambda: "".join(pen.spoken()) == TWO_HUNDRED)
    assert "".join(pen.spoken()) == TWO_HUNDRED, "not one character lost"
    assert all(len(piece) <= wand.PEN_SPEECH_MAX_CHARS for piece in pen.spoken())


async def test_what_was_pushed_is_listed_on_the_page_and_on_the_pens_reading_page(signed_in):
    hub, browser, pen = signed_in
    answer = await post(browser, "/readaloud/text", text=SENTENCE)
    await pen.eventually(lambda: pen.spoken())

    page = await get(browser, answer.location)

    kept = await pushed(hub)
    assert [item["text"] for item in kept] == [SENTENCE], "the pen's 朗读 page can list it"
    assert "已经发给笔" in page.text
    assert table_on(page.text, 3) == [[shown(kept[0]["created_at"]), SENTENCE, "再读一遍"]]


async def test_a_pushed_text_can_be_read_again(signed_in):
    hub, browser, pen = signed_in
    await post(browser, "/readaloud/text", text=SENTENCE)
    await pen.eventually(lambda: pen.spoken())
    before = len(pen.spoken())
    [item] = await pushed(hub)

    answer = await post(browser, "/readaloud/again", id=item["id"])

    assert answer.location == "/readaloud?result=sent"
    await pen.eventually(lambda: len(pen.spoken()) > before)
    assert "".join(pen.spoken()[before:]) == SENTENCE
    assert [kept["id"] for kept in await pushed(hub)] == [item["id"]], "reading again is no push"


async def test_with_no_pen_connected_the_page_says_so_and_nothing_is_kept(hub_factory):
    hub = await hub_factory(**BEHIND_THE_DOOR)
    browser = await sign_in(hub)

    page = await get(browser, "/readaloud")
    answer = await post(browser, "/readaloud/text", text=SENTENCE)
    back = await get(browser, answer.location)

    assert "笔没有连接" in page.text
    assert answer.location == "/readaloud?result=no-pen"
    assert "没有读" in back.text and "已经发给笔" not in back.text
    assert await pushed(hub) == []


async def test_blank_text_is_not_read(signed_in):
    _, browser, pen = signed_in

    answer = await post(browser, "/readaloud/text", text="   \n")

    assert answer.location == "/readaloud?result=empty"
    assert pen.spoken() == []


async def test_reading_again_what_is_not_there_anymore_says_so(signed_in):
    _, browser, pen = signed_in

    answer = await post(browser, "/readaloud/again", id="never-pushed")
    page = await get(browser, answer.location)

    assert answer.location == "/readaloud?result=gone"
    assert "已经不在" in page.text
    assert pen.spoken() == []


async def test_opening_the_page_again_after_a_push_does_not_read_it_again(signed_in):
    _, browser, pen = signed_in
    await post(browser, "/readaloud/text", text=SENTENCE)
    await pen.eventually(lambda: pen.spoken())
    once = list(pen.spoken())

    await get(browser, "/readaloud?result=sent")
    await get(browser, "/readaloud?result=sent")

    assert pen.spoken() == once


async def test_a_pushed_text_with_markup_in_it_is_shown_as_text(signed_in):
    hub, browser, _ = signed_in
    await asyncio.to_thread(
        call,
        f"{hub.http_url}/api/speak",
        {"text": A_SCRIPT},
        {"Authorization": f"Bearer {TOKEN}"},
    )
    [item] = await pushed(hub)

    page = await get(browser, "/readaloud")

    assert "<script>" not in page.text
    assert table_on(page.text, 3) == [[shown(item["created_at"]), A_SCRIPT, "再读一遍"]]
