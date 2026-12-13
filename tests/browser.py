"""Blocking helpers for the checks that stand where a program or a browser does.

In async tests, call them through `asyncio.to_thread` so the hub, which runs
on the test's event loop, can answer.
"""

import urllib.error
import urllib.request


def download(url: str) -> tuple[int, str | None, str | None, bytes]:
    """GET a file as a program does. Answers the status, the content type, the
    disposition and the bytes."""
    request = urllib.request.Request(url)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return (
                response.status,
                response.headers.get("Content-Type"),
                response.headers.get("Content-Disposition"),
                response.read(),
            )
    except urllib.error.HTTPError as error:
        return error.code, None, None, error.read()
