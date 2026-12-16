"""A stand-in for the pen's hook (qt_load_hook.c) on a Mac, for sharehttpd's tests.

The real hook lives inside the stock app at 127.0.0.1:18791: a `POST /<verb>`
saves the body to `<work>/<verb>.in`, runs `pen_cmd.sh <verb>` and answers what
the helper wrote as JSON. This one does the same with a helper given to it, on
any port, and keeps what it was asked in a log, in a thread of the test's own
process (`serve()`). It is not a script: run from tests/ as one, `import http`
would find the repository's tests/http.py before the standard library's.
"""

from __future__ import annotations

import http.server
import json
import os
import subprocess
import threading
from pathlib import Path

MARKS = set("abcdefghijklmnopqrstuvwxyz0123456789-")


class Hook(http.server.BaseHTTPRequestHandler):
    work: Path
    helper: list[str]
    log: Path
    # what the helper answers when it is told to say nothing: a hook inside an
    # app that is busy
    mute: bool = False
    # added to the helper's environment: HOOK_WORK and MUSIC_DIR, which the
    # stub reads, are the caller's to name
    env: dict = {}

    def do_POST(self):  # noqa: N802
        verb = self.path.lstrip("/").strip("/")
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else b""
        (self.work / f"{verb}.in").write_bytes(body)
        with self.log.open("a") as log:
            log.write(json.dumps({"verb": verb, "body": body.decode("utf-8", "replace")}) + "\n")
        if self.mute:
            return  # closes without a word
        if not verb or not set(verb) <= MARKS:
            self._answer({"ok": False, "error": "bad_verb"})
            return
        proc = subprocess.run(
            [*self.helper, verb],
            capture_output=True,
            text=True,
            timeout=30,
            env={**os.environ, **self.env},
        )
        out = proc.stdout.strip()
        try:
            self._answer(json.loads(out) if out else {"ok": False, "error": "helper_failed"})
        except json.JSONDecodeError:
            self._answer({"ok": False, "error": "helper_failed"})

    def _answer(self, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # quiet
        pass


def serve(
    work: Path,
    helper: list[str],
    log: Path,
    port: int,
    *,
    mute: bool = False,
    env: dict | None = None,
) -> http.server.ThreadingHTTPServer:
    """The hook on 127.0.0.1:<port>, in a thread of this process."""
    Hook.work, Hook.helper, Hook.log, Hook.mute, Hook.env = work, helper, log, mute, dict(env or {})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Hook)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
