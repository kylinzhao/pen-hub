#!/usr/bin/env python3
"""pull_server.py — receive files that the pen sends over Wi‑Fi with curl.

    python3 pull_server.py <directory> [port]      # default port 9072

Answers PUT and POST to any path: the body is saved under <directory> with the
last path segment as its name (letters, digits, dot, dash and underscore only,
64 characters at most), and the reply is one line, `<sha256> <bytes>`. A
screenshot leaves the pen as `curl --data-binary @/dev/fb0`, so nothing is
written on the pen.

USB adb wedges on transfers over about 50 KB, which is why large bytes leave
the pen this way instead.
"""

from __future__ import annotations

import hashlib
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MAX_BODY_BYTES = 32 * 1024 * 1024
REFUSAL = b"need a plain name and a Content-Length under 32 MB\n"


class Pull(BaseHTTPRequestHandler):
    directory: Path
    lock = threading.Lock()

    def do_PUT(self) -> None:
        self._save()

    def do_POST(self) -> None:
        self._save()

    def _save(self) -> None:
        name = self.path.rstrip("/").rpartition("/")[2]
        size = self.headers.get("Content-Length")
        if size is None:
            self._reply(411, REFUSAL)
            return
        if not SAFE_NAME.match(name) or not 0 <= int(size) <= MAX_BODY_BYTES:
            self._reply(400, REFUSAL)
            return
        body = self.rfile.read(int(size))
        digest = hashlib.sha256(body).hexdigest()
        with self.lock:
            (self.directory / name).write_bytes(body)
        self._reply(200, f"{digest} {len(body)}\n".encode())

    def _reply(self, status: int, payload: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        sys.stderr.write("pull: %s\n" % (format % args))


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        sys.exit(__doc__)
    directory = Path(argv[1])
    directory.mkdir(parents=True, exist_ok=True)
    port = int(argv[2]) if len(argv) > 2 else 9072
    server = ThreadingHTTPServer(("0.0.0.0", port), type("Pull", (Pull,), {"directory": directory}))
    print(f"pull server: {directory} on {port}", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
