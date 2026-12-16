"""Blocking helpers for the checks that stand where a program or a browser does.

In async tests, call them through `asyncio.to_thread` so the hub, which runs
on the test's event loop, can answer.
"""

import asyncio
import html
import json
import re
from dataclasses import dataclass
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

from pen_hub import webtext
from pen_hub.owner import COOKIE, hash_passphrase
from tests.http import call

PASSPHRASE = "山那边有一座蓝色的房子"
# What locks a hub for the checks. The hash is cheap to check, so no check waits on scrypt.
LOCKED = {"owner_password_hash": hash_passphrase(PASSPHRASE, n=1024)}
# The home server sets a token too: the program that carries the lookups off the
# pen presents it, and a program without it is refused like anybody else.
TOKEN = "s3cret"
BEHIND_THE_DOOR = {**LOCKED, "api_token": TOKEN}

# What a phone's browser sends with every request. The backend reads a browser
# by the first of these.
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
}


def download(url: str) -> tuple[int, str | None, str | None, bytes]:
    """GET a file as a program does. Answers the status, the content type, the
    disposition and the bytes."""
    request = Request(url)
    try:
        with urlopen(request, timeout=10) as response:
            return (
                response.status,
                response.headers.get("Content-Type"),
                response.headers.get("Content-Disposition"),
                response.read(),
            )
    except HTTPError as error:
        return error.code, None, None, error.read()


@dataclass(frozen=True, slots=True)
class Answer:
    """What a browser got back: the status, where it was sent, the cookie it was
    given, and the body."""

    status: int
    location: str
    cookie: str
    retry_after: str
    body: bytes

    @property
    def text(self) -> str:
        return self.body.decode("utf-8")


class _Stays(HTTPRedirectHandler):
    """A browser for the checks. It does not follow a redirect: the checks read it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl) -> None:
        return None


class Browser:
    """A browser at the backend: a cookie it keeps, forms it posts, redirects it reports."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.cookie: str | None = None

    def get(self, path: str) -> Answer:
        return self._send("GET", path, None)

    def post(self, path: str, **fields: str) -> Answer:
        return self._send("POST", path, urlencode(fields).encode("utf-8"))

    def _send(self, method: str, path: str, body: bytes | None) -> Answer:
        headers = dict(BROWSER_HEADERS)
        if self.cookie is not None:
            headers["Cookie"] = f"{COOKIE}={self.cookie}"
        request = Request(self.base_url + path, data=body, headers=headers, method=method)
        try:
            # Longer than the hub's own wait for a page: where a connection to an
            # address nobody answers is not refused but hangs (127.0.0.2 on every macOS
            # measured: 203 on 2026-12-16, the development Mac too), the hub answers at
            # its timeout, and the check must still be there to read it.
            response = build_opener(_Stays).open(request, timeout=webtext.TIMEOUT_S + 5)
        except HTTPError as error:
            response = error
        with response:
            answer = Answer(
                response.getcode(),
                response.headers.get("Location", ""),
                response.headers.get("Set-Cookie", ""),
                response.headers.get("Retry-After", ""),
                response.read(),
            )
        if answer.cookie:
            self.cookie = answer.cookie.split(";", 1)[0].partition("=")[2] or None
        return answer


async def sign_in(hub) -> Browser:
    """A browser that has given the passphrase of a hub locked with LOCKED."""
    browser = Browser(hub.http_url)
    answer = await asyncio.to_thread(browser.post, "/login", passphrase=PASSPHRASE)
    assert answer.status == 303, "the browser did not get in"
    return browser


async def get(browser: Browser, path: str) -> Answer:
    return await asyncio.to_thread(browser.get, path)


async def post(browser: Browser, path: str, **fields: str) -> Answer:
    return await asyncio.to_thread(browser.post, path, **fields)


async def post_lookups(hub, records: list[dict]) -> None:
    """Lookups posted the way whatever carries them off the pen posts them
    (tests/e2e/test_word_book.py)."""
    status, body = await asyncio.to_thread(
        call,
        f"{hub.http_url}/api/lookups",
        {"lookups": records},
        {"Authorization": f"Bearer {TOKEN}"},
    )
    assert (status, json.loads(body)) == (200, {"added": len(records), "known": 0})


def shown(iso_time: str) -> str:
    """An ISO time from the hub as a page shows it: the hub's own zone, and without
    the year when it is this one."""
    local = datetime.fromisoformat(iso_time).astimezone()
    pattern = "%m-%d %H:%M" if local.year == datetime.now().year else "%Y-%m-%d %H:%M"
    return local.strftime(pattern)


def written(iso_time: str) -> str:
    """An ISO time from the hub as an export writes it: the hub's own zone, with its offset."""
    return datetime.fromisoformat(iso_time).astimezone().isoformat(timespec="seconds")


def table_on(page: str, columns: int) -> list[list[str]]:
    """The table on a page, row by row, each cell as the text a person reads."""
    cells = [
        html.unescape(re.sub(r"<[^>]+>", "", found))
        for found in re.findall(r"<td[^>]*>(.*?)</td>", page, flags=re.S)
    ]
    return [cells[at : at + columns] for at in range(0, len(cells), columns)]
