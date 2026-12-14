"""A web page as the text a person reads."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest

from pen_hub import webtext

A_PAGE = """
<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>小马过河</title>
<style>body { color: red } .never-shown::after { content: "样式里的字" }</style>
<script>var hidden = "脚本里的字"; document.write("<p>脚本写出来的段落</p>");</script>
</head>
<body>
<nav><a href="/">首页</a> <a href="/stories">故事</a></nav>
<h1>小马过河</h1>
<p>马棚里住着一匹老马和一匹小马。
   有一天，老马对小马说：“你已经长大了，能帮妈妈做点事吗？”</p>
<p>小马 &amp; 妈妈 <b>蹦蹦跳跳</b> 地来到河边。&#23567;&#39532;问：“这条河深不deep&#63;</p>
<ul><li>老牛说：水很浅。</li><li>松鼠说：水很深。</li></ul>
<table><tr><td>作者</td><td>彭文席</td></tr></table>
<!-- 注释里的字 -->
<noscript>请打开脚本</noscript>
<svg><text>图里的字</text></svg>
<div>结尾的一句<br>换行之后的一句</div>
</body>
</html>
"""

PARAGRAPHS = [
    "首页 故事",
    "小马过河",
    "马棚里住着一匹老马和一匹小马。有一天，老马对小马说：“你已经长大了，能帮妈妈做点事吗？”",
    "小马 & 妈妈 蹦蹦跳跳 地来到河边。小马问：“这条河深不deep?",
    "老牛说：水很浅。",
    "松鼠说：水很深。",
    "作者",
    "彭文席",
    "结尾的一句",
    "换行之后的一句",
]


def test_a_page_reads_as_its_paragraphs_and_nothing_else():
    lines = webtext.text_of(A_PAGE).split("\n")

    assert lines == PARAGRAPHS


def test_a_script_that_never_ends_takes_what_follows_with_it():
    # A browser reads everything after an unclosed script as script.
    text = webtext.text_of("<p>读得到的一句</p><script>var x = 1;<p>读不到的一句</p>")

    assert text == "读得到的一句"


def test_a_page_with_nothing_to_read_is_empty():
    page = "<html><head><title>只有标题</title></head><body><img src='a.png'></body></html>"

    assert webtext.text_of(page) == ""


@asynccontextmanager
async def serving(
    content_type: str, body: bytes, status: int = 200
) -> AsyncIterator[tuple[str, list[str]]]:
    """One page on loopback, answered to anyone who asks. Names its address and
    keeps the heads of the requests it got."""
    heads: list[str] = []

    async def answer(reader, writer) -> None:
        heads.append((await reader.readuntil(b"\r\n\r\n")).decode("latin-1"))
        head = (
            f"HTTP/1.1 {status} Whatever\r\n"
            f"Content-Type: {content_type}\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n"
        )
        writer.write(head.encode("latin-1") + body)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(answer, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}/story", heads
    finally:
        server.close()
        await server.wait_closed()


async def test_a_page_comes_over_http_as_its_paragraphs():
    async with serving("text/html; charset=utf-8", A_PAGE.encode("utf-8")) as (url, heads):
        text = await webtext.fetch(url)

    assert text == "\n".join(PARAGRAPHS)
    assert "pen-hub" in heads[0], "the fetch tells the site what it is"


async def test_a_page_in_another_charset_is_read_right():
    page = '<html><head><meta charset="gb2312"></head><body><p>小马过河</p></body></html>'
    async with serving("text/html", page.encode("gb18030")) as (url, _):
        text = await webtext.fetch(url)

    assert text == "小马过河"


async def test_plain_text_comes_as_its_lines():
    async with serving("text/plain; charset=utf-8", "第一行\n\n  第二行  \n".encode()) as (url, _):
        text = await webtext.fetch(url)

    assert text == "第一行\n第二行"


@pytest.mark.parametrize(
    "kind, body",
    [
        ("image/png", b"\x89PNG\r\n\x1a\n"),
        ("application/pdf", b"%PDF-1.4"),
        ("text/html; charset=utf-8", b"<html><body></body></html>"),
        ("text/plain", b"  \n"),
    ],
    ids=["a-picture", "a-pdf", "an-empty-page", "blank-text"],
)
async def test_what_has_no_text_to_read_is_unreadable(kind, body):
    async with serving(kind, body) as (url, _):
        with pytest.raises(webtext.Unreadable):
            await webtext.fetch(url)


async def test_a_page_that_answers_with_an_error_is_unreadable():
    async with serving("text/html", b"<p>not here</p>", status=404) as (url, _):
        with pytest.raises(webtext.Unreadable):
            await webtext.fetch(url)


@pytest.mark.parametrize(
    "address",
    ["file:///etc/hosts", "ftp://example.com/story.txt", "javascript:alert(1)", "story.html", ""],
)
async def test_an_address_that_is_not_a_web_page_is_unreadable(address):
    with pytest.raises(webtext.Unreadable):
        await webtext.fetch(address)


async def test_a_page_nobody_answers_is_unreadable():
    async with serving("text/html", b"<p>x</p>") as (url, _):
        pass

    with pytest.raises(webtext.Unreadable):
        await webtext.fetch(url)
