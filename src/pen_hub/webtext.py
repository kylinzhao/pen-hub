"""A web page as the text a person reads, for the owner to push to the pen.

`fetch(url)` gets a page over HTTP or HTTPS and answers its text. The markup
goes, scripts and styles with it, and each block of text stays its own
paragraph. The owner's backend shows the text as a preview and cuts it there,
because nobody should have a page read aloud unseen.

The reading keeps what a page shows, in its order, and no more. The bars
around an article come with the article, because telling one from the other
would be a guess. The owner sees the text before the pen reads any of it, and
can cut it in the preview.
"""

from __future__ import annotations

import asyncio
import re
from html.parser import HTMLParser
from http.client import HTTPException
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

TIMEOUT_S = 10.0
MAX_BYTES = 2 * 1024 * 1024
# The most a preview holds. A page read aloud is heard, not skimmed, and the
# owner confirms every character of it first.
MAX_CHARS = 2000
# The "compatible" convention: it says it is a program, and sites that turn
# unknown agents away still answer it.
USER_AGENT = "Mozilla/5.0 (compatible; pen-hub/0.1)"

_DECLARED = re.compile(rb"""<meta[^>]+charset=["']?([a-zA-Z0-9_-]+)""", re.IGNORECASE)
# A line break between two Chinese characters is the editor's, not a pause.
_LINE_BREAK = re.compile(
    r"(?<=[\u2e80-\u9fff\uff00-\uffef])[ \t]*\n\s*(?=[\u2e80-\u9fff\uff00-\uffef])"
)


class Unreadable(Exception):
    """Nothing could be read at the address: it is not a web page's, the way there
    failed, or the page has no text."""


async def fetch(url: str) -> str:
    """The text of the page at `url`, one paragraph a line, whole. Raises Unreadable."""
    return await asyncio.to_thread(_read, url)


def text_of(page: str) -> str:
    """The paragraphs of a page's markup, one a line."""
    reader = _Reader()
    reader.feed(page)
    reader.close()
    reader.end_paragraph()
    return "\n".join(reader.paragraphs)


def _read(url: str) -> str:
    address = urlsplit(url)
    if address.scheme not in ("http", "https") or not address.netloc:
        raise Unreadable("not an http or https address")
    try:
        request = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(request, timeout=TIMEOUT_S) as response:
            kind = response.headers.get_content_type()
            body = response.read(MAX_BYTES + 1)
            charset = response.headers.get_content_charset() or _declared(body) or "utf-8"
    except (OSError, HTTPException, ValueError) as failure:
        raise Unreadable(str(failure)) from None
    try:
        decoded = body.decode(charset, errors="replace")
    except LookupError:
        decoded = body.decode("utf-8", errors="replace")
    if kind in ("text/html", "application/xhtml+xml"):
        text = text_of(decoded)
    elif kind.startswith("text/"):
        text = "\n".join(line.strip() for line in decoded.splitlines() if line.strip())
    else:
        raise Unreadable(f"{kind} is not a page with text")
    if not text.strip():
        raise Unreadable("the page has no text")
    return text.strip()


def _declared(body: bytes) -> str | None:
    """The charset a page says it is written in, before the browser would know."""
    found = _DECLARED.search(body[:4096])
    return found.group(1).decode("ascii") if found else None


class _Reader(HTMLParser):
    """Collects the text a person reads. What is never shown, a script or a style,
    is skipped whole, and the edge of a block ends the paragraph being gathered."""

    SKIPPED = frozenset("script style noscript template title svg iframe".split())
    BLOCKS = frozenset(
        "address article aside blockquote body br caption dd details dialog div dl dt "
        "fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 header hr html li main "
        "nav ol p pre section summary table tbody td tfoot th thead tr ul".split()
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.paragraphs: list[str] = []
        self._skipping = 0
        self._gathering: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIPPED:
            self._skipping += 1
        elif not self._skipping and tag in self.BLOCKS:
            self.end_paragraph()

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIPPED:
            self._skipping = max(0, self._skipping - 1)
        elif not self._skipping and tag in self.BLOCKS:
            self.end_paragraph()

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            self._gathering.append(data)

    def end_paragraph(self) -> None:
        paragraph = " ".join(_LINE_BREAK.sub("", "".join(self._gathering)).split())
        self._gathering.clear()
        if paragraph:
            self.paragraphs.append(paragraph)
