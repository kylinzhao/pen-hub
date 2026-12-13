"""Blocking HTTP helper. In async tests, call it through `asyncio.to_thread`
so the hub, which runs on the test's event loop, can answer."""

import json
import urllib.error
import urllib.request


def call(url: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, bytes]:
    request = urllib.request.Request(
        url,
        data=None if body is None else json.dumps(body, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="GET" if body is None else "POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()
