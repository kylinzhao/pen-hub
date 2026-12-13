"""Requirement 7, the backend's half: text pasted on the backend is read on the pen
whole, and what was pushed can be read again from the backend.

The pen's half, its 朗读 page, is checked in test_launcher.py.
"""

import asyncio
import html
import json
import re
from collections.abc import AsyncIterator, Callable

import pytest

from pen_hub import webtext
from pen_hub.contracts import wand
from sim.pen_sim import PenSim
from tests.browser import BEHIND_THE_DOOR, TOKEN, get, post, shown, sign_in, table_on
from tests.http import call

SENTENCE = "春天来了，小燕子从南方飞回来了，它在屋檐下搭了一个窝。"
TWO_HUNDRED = (SENTENCE * 10)[:199] + "。"
A_SCRIPT = "<script>读不出这一段</script>"

# A story as a site serves it, with a style, a script and a bar of links around it.
A_STORY = (
    '<!doctype html><html><head><meta charset="utf-8"><title>小马过河</title>'
    '<style>.x::after{content: "样式里的字"}</style>'
    '<script>var hidden = "脚本里的字"; document.write("<p>脚本写出来的段落</p>");</script>'
    '</head><body><nav><a href="/">首页</a> <a href="/stories">故事</a></nav>'
    "<h1>小马过河</h1><p>马棚里住着一匹老马和一匹小马。</p>"
    "<p>小马 &amp; 妈妈来到河边。&lt;script&gt;这不是脚本&lt;/script&gt;</p></body></html>"
)
ITS_TEXT = (
    "首页 故事\n小马过河\n马棚里住着一匹老马和一匹小马。\n"
    "小马 & 妈妈来到河边。<script>这不是脚本</script>"
)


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


@pytest.fixture
async def site() -> AsyncIterator[Callable[[str], str]]:
    """A website on loopback: a story, a story too long to show whole, and a picture.
    Answers where a path is to be found."""
    long_story = "<html><body>" + f"<p>{SENTENCE}</p>" * 100 + "</body></html>"
    pages = {
        "/story": ("text/html; charset=utf-8", A_STORY.encode("utf-8")),
        "/long": ("text/html; charset=utf-8", long_story.encode("utf-8")),
        "/picture": ("image/png", b"\x89PNG\r\n\x1a\n"),
    }

    async def answer(reader, writer) -> None:
        head = (await reader.readuntil(b"\r\n\r\n")).decode("latin-1")
        wanted = head.split(" ", 2)[1].split("?", 1)[0]
        kind, body = pages.get(wanted, ("text/html; charset=utf-8", "<p>没有这一页</p>".encode()))
        reply = f"HTTP/1.1 200 OK\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n\r\n"
        writer.write(reply.encode("latin-1") + body)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(answer, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        yield lambda path: f"http://127.0.0.1:{port}{path}"
    finally:
        server.close()
        await server.wait_closed()


def held_in(preview: str) -> str:
    """The text a preview page holds, as the owner would confirm it."""
    [held] = re.findall(r'<textarea name="text" rows="14">(.*?)</textarea>', preview, flags=re.S)
    return html.unescape(held)


async def test_a_link_becomes_a_preview_and_the_pen_hears_nothing_yet(signed_in, site):
    _, browser, pen = signed_in

    preview = await post(browser, "/readaloud/link", url=site("/story"))

    assert preview.status == 200
    assert held_in(preview.text) == ITS_TEXT
    assert "样式里的字" not in preview.text and "脚本里的字" not in preview.text
    assert '<form method="post" action="/readaloud/text"' in preview.text, "confirmed by a form"
    assert pen.spoken() == [], "the pen waits for the owner"


async def test_confirming_the_preview_makes_the_pen_read_what_the_owner_left(signed_in, site):
    hub, browser, pen = signed_in
    preview = await post(browser, "/readaloud/link", url=site("/story"))
    left_by_the_owner = held_in(preview.text).splitlines()[2]

    answer = await post(browser, "/readaloud/text", text=left_by_the_owner)

    assert answer.location == "/readaloud?result=sent"
    await pen.eventually(lambda: pen.spoken())
    assert "".join(pen.spoken()) == left_by_the_owner
    assert [item["text"] for item in await pushed(hub)] == [left_by_the_owner]


async def test_a_story_too_long_to_show_whole_is_cut_at_2000_characters(signed_in, site):
    _, browser, pen = signed_in

    preview = await post(browser, "/readaloud/link", url=site("/long"))

    assert len(held_in(preview.text)) == webtext.MAX_CHARS == 2000
    assert "只取了前 2000 字" in preview.text
    assert pen.spoken() == []


async def test_a_preview_shows_markup_as_text(signed_in, site):
    _, browser, _ = signed_in

    preview = await post(browser, "/readaloud/link", url=site("/story?q=") + "<b>bold</b>")

    assert preview.status == 200
    assert "<script>这不是脚本" not in preview.text and "<b>bold</b>" not in preview.text
    assert "&lt;script&gt;这不是脚本&lt;/script&gt;" in preview.text
    assert "&lt;b&gt;bold&lt;/b&gt;" in preview.text


@pytest.mark.parametrize(
    "what", ["a-picture", "a-file-on-the-hub", "a-page-nobody-answers", "nothing"]
)
async def test_a_link_with_nothing_to_read_says_so_and_the_pen_hears_nothing(signed_in, site, what):
    _, browser, pen = signed_in
    url = {
        "a-picture": site("/picture"),
        "a-file-on-the-hub": "file:///etc/hosts",
        "a-page-nobody-answers": site("/nope").replace("127.0.0.1", "127.0.0.2"),
        "nothing": "",
    }[what]

    answer = await post(browser, "/readaloud/link", url=url)
    page = await get(browser, answer.location)

    assert answer.location == "/readaloud?result=bad-link"
    assert "打不开" in page.text
    assert "127.0.0.1" not in page.text and "etc/hosts" not in page.text, (
        "the address is not echoed"
    )
    assert pen.spoken() == []
