"""deploy/203/probes/n_read_photo_route.py — POST /api/pen/read-photo on the release's
own code, as the pen's 识图朗读 page sends it, timed, on an instance for the moment.

    <a venv's python> -I deploy/203/probes/n_read_photo_route.py <the venv's python> <source dir>
        <models dir> <one_line_zh_en.nv12.zlib> [times]

The instance binds 127.0.0.1 alone on 8795, 8768 and 8769, keeps its data in a
directory of its own that is removed afterwards, reads the model from the
directory it is given, and has Hermes pointed at a closed port: it touches
nothing of the hub's. The first readings are in
docs/evidence/2026-12-16T1151-203-read-photo-route.txt. Prints the answer of each
request with its seconds.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

PORTS = {
    "PEN_HUB_BIND_HOST": "127.0.0.1",
    "PEN_HUB_HTTP_PORT": "8795",
    "PEN_HUB_TCP_PORT": "8768",
    "PEN_HUB_DISCOVERY_UDP_PORT": "8769",
    "PEN_HUB_HERMES_SESSION_ID": "pen-hub:deploy-check",
    "PEN_HUB_HERMES_BASE_URL": "http://127.0.0.1:9/v1",
}
BASE = "http://127.0.0.1:8795"


def get(path: str, timeout: float = 3.0) -> bytes:
    with urllib.request.urlopen(BASE + path, timeout=timeout) as response:
        return response.read()


def post_photo(frame: bytes) -> tuple[int, float, bytes]:
    request = urllib.request.Request(
        BASE + "/api/pen/read-photo",
        data=frame,
        headers={"Content-Type": "application/octet-stream"},
        method="POST",
    )
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.status, time.perf_counter() - started, response.read()


def listening(pid: int) -> str:
    done = subprocess.run(
        ["lsof", "-nP", "-a", "-p", str(pid), "-i"], capture_output=True, text=True
    )
    return " ".join(sorted({" ".join(line.split()[-2:]) for line in done.stdout.splitlines()[1:]}))


def main() -> None:
    python, source, models, fixture = (Path(a) for a in sys.argv[1:5])
    times = int(sys.argv[5]) if len(sys.argv) > 5 else 5
    frame = zlib.decompress(fixture.read_bytes())
    print(f"{python}; code from {source}; frame {len(frame)} bytes of {fixture.name}")
    with tempfile.TemporaryDirectory(prefix="pen-hub-read-photo-") as work:
        (Path(work) / "data").mkdir()
        with open(Path(work) / "hub.log", "wb") as sink:
            hub = subprocess.Popen(
                [str(python), "-m", "pen_hub"],
                cwd=work,
                env={
                    **os.environ,
                    "PYTHONPATH": str(source),
                    **PORTS,
                    "PEN_HUB_ASR_MODEL_DIR": str(models),
                },
                stdout=sink,
                stderr=subprocess.STDOUT,
            )
        try:
            started = time.perf_counter()
            health = b""
            while time.perf_counter() - started < 60:
                try:
                    health = get("/healthz", timeout=2)
                    break
                except (OSError, urllib.error.URLError):
                    time.sleep(1)
            print(
                f"up after {time.perf_counter() - started:.0f} s; /healthz "
                f"{health.decode(errors='replace')}; listening on {listening(hub.pid)}"
            )
            for n in range(1, times + 1):
                try:
                    status, seconds, body = post_photo(frame)
                except OSError as error:
                    print(f"#{n}: {error!r}")
                    continue
                text = ""
                try:
                    text = json.loads(body).get("text", "")
                except ValueError:
                    pass
                right = "小猫在花园里追蝴蝶" in text and "quick brown fox" in text
                print(
                    f"#{n}: HTTP {status} in {seconds:.2f} s; {len(text)} characters; "
                    f"{'the whole line' if right else 'NOT the whole line'}; {body.decode()}"
                )
        finally:
            hub.send_signal(signal.SIGTERM)
            try:
                hub.wait(timeout=20)
            except subprocess.TimeoutExpired:
                hub.kill()
                hub.wait()
            print(f"stopped with SIGTERM, exit {hub.returncode}")
            print("its log:", (Path(work) / "hub.log").read_text(errors="replace").strip())
    still = socket.socket()
    still.settimeout(1)
    print("8795 after:", "listening" if still.connect_ex(("127.0.0.1", 8795)) == 0 else "closed")
    still.close()


if __name__ == "__main__":
    main()
