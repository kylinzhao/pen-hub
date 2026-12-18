"""The recorder's bridge on the computer: the pen's recordings over the USB cable.

With the pen on its cable the owner opens http://127.0.0.1:8792/ and sees, plays,
downloads and deletes the recordings on the pen. The page is the one that this
bridge and the pen's own `sharehttpd` both serve (`pen_hub/share/index.html`),
and both answer the API of `docs/research/recorder.md` section 4:
`tests/test_share_api.py` holds each of them to it.

The cable carries adb only, and one transfer over about 50 KB wedges the pen's
adbd until the cable is replugged. So `AdbPen` reads a file in blocks of at most
32 KB, each cut out on the pen with `dd` and pulled in an adb call of its own
(614 to 632 KB/s measured on 2026-12-14, every sha256 equal to the pen's). The
routes depend on `AdbPen` alone for everything about adb, so the tests give them
a fake and start no adb.

    uv run python -m pen_hub.recorder_usb [--serial S] [--adb PATH] [--port N]

It binds 127.0.0.1 only.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import shlex
import signal
import subprocess
import tempfile
import threading
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, replace
from importlib import resources
from pathlib import Path

from pen_hub.http import HttpServer, Request, Response, Router

log = logging.getLogger(__name__)

HOST = "127.0.0.1"
PORT = 8792
SERIAL = "47834a6b4c257c36"
RECORDINGS = os.environ.get("PEN_HUB_PEN_RECORDINGS", "/mnt/sdcard/vibewand/recordings")
INDEX = f"{RECORDINGS}/index.tsv"
HELPER = os.environ.get("PEN_HUB_PEN_HELPER", "/userdata/vibewand/unified/recorder_once.sh")
PAGE = 4096  # `dd` reads whole pages, so a block is a whole number of them
BLOCK = 8 * PAGE  # 32 KB in one adb pull: under the size that wedges adbd
ADB_TIMEOUT_S = 20.0
# Only a page that came from this computer's own address is answered: a name
# made to resolve to 127.0.0.1 would otherwise read the recordings from a site.
OWN_HOST = re.compile(r"^(127\.0\.0\.1|localhost)(:\d+)?$")
REMOTE = "/tmp/pen-recorder-block"  # the pen's copy of the block being pulled
ID = re.compile(r"[A-Za-z0-9_-]+")
UNSATISFIABLE = -1

# (method, path) -> what answers it. One table, for the routes and for 405 and 404.
ROUTES: dict[tuple[str, str], str] = {
    ("GET", "/"): "page",
    ("HEAD", "/"): "page",
    ("GET", "/api/ping"): "ping",
    ("HEAD", "/api/ping"): "ping",
    ("GET", "/api/list"): "list",
    ("HEAD", "/api/list"): "list",
    ("GET", "/api/file/*"): "file",
    ("HEAD", "/api/file/*"): "file",
    ("POST", "/api/delete"): "delete",
}
FILE_METHODS = ("GET", "HEAD")


class PenGone(Exception):
    """The pen stopped answering before the request was answered."""


class NoPen(PenGone):
    """No pen on adb. Nothing can be asked until the cable is in."""


class NoRecorder(PenGone):
    """A pen on adb, without the recorder's helper: the batch was not applied to it."""


@dataclass(frozen=True, slots=True)
class Recording:
    id: str
    file: str
    t: int
    dur: int
    bytes: int

    def json(self) -> dict:
        return {"id": self.id, "file": self.file, "t": self.t, "dur": self.dur, "bytes": self.bytes}


def is_name(name: str) -> bool:
    """Whether a line's `file` can be opened inside the recordings directory: plain
    ASCII with no slash, so no line can reach outside it. Spaces are allowed."""
    return (
        name not in ("", ".", "..")
        and name.isascii()
        and not set(c for c in name if c == "/" or ord(c) < 32 or ord(c) == 127)
    )


def parse_index(text: str) -> tuple[Recording, ...]:
    """The lines of index.tsv, oldest first, as the helper writes them. The rest is skipped."""
    rows = []
    for line in text.replace("\r\n", "\n").split("\n"):
        fields = line.split("\t")
        if len(fields) != 5 or not all(field.isascii() for field in fields):
            continue
        ident, name, start, dur, size = fields
        if not (
            ID.fullmatch(ident)
            and is_name(name)
            and start.isdigit()
            and dur.isdigit()
            and size.isdigit()
        ):
            continue
        rows.append(Recording(ident, name, int(start), int(dur), int(size)))
    return tuple(rows)


def byte_range(header: str | None, size: int) -> tuple[int, int] | None:
    """What a Range header asks of a file of `size` bytes: None for the whole file,
    the first and last byte it wants, both included, or UNSATISFIABLE. A header that
    is not one `bytes=` range is ignored, as a browser that sends several expects."""
    if header is None:
        return None
    unit, equal, spec = header.strip().partition("=")
    if not equal or unit.strip().lower() != "bytes" or "," in spec:
        return None
    first, dash, last = spec.strip().partition("-")

    def digits(part: str) -> bool:
        return part != "" and part.isascii() and part.isdigit()

    if not dash:
        return None
    if first == "":
        if not digits(last):
            return None
        return (
            UNSATISFIABLE if int(last) == 0 or size == 0 else (max(0, size - int(last)), size - 1)
        )
    if not digits(first) or (last != "" and not digits(last)):
        return None
    start = int(first)
    if start >= size:
        return UNSATISFIABLE
    end = size - 1 if last == "" else min(int(last), size - 1)
    return None if end < start else (start, end)


class AdbPen:
    """The pen over its cable: the recordings directory read in blocks, and the helper."""

    def __init__(
        self, adb: str | None = None, serial: str | None = None, scratch: Path | None = None
    ):
        self._adb = str(
            adb or os.environ.get("ADB") or Path.home() / "android-sdk/platform-tools/adb"
        )
        self._serial = serial or os.environ.get("SERIAL") or SERIAL
        self._scratch = scratch or Path(tempfile.gettempdir()) / f"pen-recorder-usb-{self._serial}"
        # One block at a time: the pen's scratch file is shared by every request.
        self._lock = threading.Lock()

    # What the routes depend on.

    def ping(self) -> None:
        state = self._run("get-state").stdout.decode(errors="replace").strip()
        if state != "device":
            raise NoPen(f"the pen {self._serial} is not on adb ({state or 'no answer'})")
        if self.shell(f"test -x {HELPER} && echo yes").strip() != "yes":
            raise NoRecorder(f"{HELPER} is not on the pen")

    def sync(self) -> None:
        """One call of the helper before a list: it files a recording that ended
        without a stop (the pen died while recording), which it does on any call.
        A pen that cannot be asked is left to `listing` to say."""
        try:
            self.shell(f"sh {HELPER} rec-state >/dev/null 2>&1")
        except PenGone:
            pass

    def listing_synced(self) -> dict:
        self.sync()
        return self.listing()

    def listing(self) -> dict:
        rows = parse_index(self.text(INDEX))
        return {
            "ok": True,
            "count": len(rows),
            "total_bytes": sum(row.bytes for row in rows),
            "free": self._free(),
            "recordings": [row.json() for row in reversed(rows)],
        }

    def delete(self, ident: str) -> dict:
        if not ID.fullmatch(ident):  # an id with a path in it never reaches the pen
            return {"ok": False, "error": "unknown_id"}
        return self.ask_delete(ident)

    def text(self, path: str) -> str:
        # Until the first recording the pen has no index at all: that is an empty one.
        said = self.shell(f"wc -c < {shlex.quote(path)} 2>/dev/null || echo 0").strip()
        if not said.isdigit():
            raise PenGone(f"the pen did not say how long {path} is: {said[:80]!r}")
        size = int(said)
        if size == 0:
            return ""
        if size <= BLOCK:
            return self.shell(f"cat {shlex.quote(path)}")
        return b"".join(self.pieces(path, 0, size)).decode("utf-8", errors="replace")

    def pieces(self, path: str, offset: int, length: int) -> Iterator[bytes]:
        """The `length` bytes of the file from `offset`, as they arrive, a block at a time."""
        done = 0
        while done < length:
            at, left = offset + done, length - done
            page, skip = divmod(at, PAGE)
            pages = min(BLOCK // PAGE, -(-(skip + left) // PAGE))
            block = self.blocks(path, page, pages)
            have = block[skip : skip + min(pages * PAGE - skip, left)]
            yield have  # what the pen still holds of it, and then the truth: a short file
            if len(have) < min(pages * PAGE - skip, left):
                raise PenGone(f"{path} on the pen is shorter than its line says")
            done += len(have)

    def ask_delete(self, ident: str) -> dict:
        lines = self.shell(f"sh {HELPER} rec-delete {ident}").strip().splitlines()
        try:
            answer = json.loads(lines[-1]) if lines else {}
        except ValueError:
            answer = {}
        if not isinstance(answer, dict) or "ok" not in answer:
            raise PenGone(f"the pen's recorder did not answer: {lines[-1:]!r}")
        return answer

    # The cable.

    def blocks(self, path: str, page: int, pages: int) -> bytes:
        """`pages` pages of the file from page `page`, in one `dd` and one pull of its own."""
        with self._lock:
            self._scratch.mkdir(parents=True, exist_ok=True)
            local = self._scratch / "block"
            cut = f"dd if={shlex.quote(path)} of={REMOTE} bs={PAGE} skip={page} count={pages}"
            # The last block goes before this one is cut. A dd that fails, because
            # the recording was deleted under the download, must not leave that
            # older block standing in for the one asked for.
            self.shell(f"rm -f {REMOTE}; {cut} 2>/dev/null")
            local.unlink(missing_ok=True)
            self._run("pull", REMOTE, str(local))
            block = local.read_bytes()
            if len(block) > pages * PAGE:
                raise PenGone("the pen sent more than the block that was asked for")
            return block

    def shell(self, command: str) -> str:
        # adb ends lines with CRLF on this pen; text is read without them.
        return (
            self._run("shell", command)
            .stdout.decode("utf-8", errors="replace")
            .replace("\r\n", "\n")
        )

    def _free(self) -> int | None:
        lines = self.shell(f"df -k {RECORDINGS}").split("\n")
        try:
            return int(lines[1].split()[3]) * 1024
        except (IndexError, ValueError):
            return None

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        try:
            # stdin is never a pipe: it makes the pen's shell a pty that never ends.
            proc = subprocess.run(
                [self._adb, "-s", self._serial, *args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=ADB_TIMEOUT_S,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise PenGone(f"adb {args[0]} did not answer in {ADB_TIMEOUT_S:g} s") from error
        except OSError as error:
            raise NoPen(f"no adb at {self._adb}") from error
        if proc.returncode != 0:
            said = proc.stderr.decode(errors="replace").strip()
            gone = (
                NoPen
                if "device" in said and ("not found" in said or "offline" in said)
                else PenGone
            )
            raise gone(said or f"adb {args[0]} exited with {proc.returncode}")
        return proc


# The routes.


async def _nothing() -> AsyncIterator[bytes]:
    return
    yield b""


async def _threaded(pieces: Iterator[bytes]) -> AsyncIterator[bytes]:
    """The blocking pieces, read one at a time off the loop: the cable takes 50 ms a block."""
    it = iter(pieces)
    while (piece := await asyncio.to_thread(next, it, None)) is not None:
        yield piece


def reply(
    method: str, status: int, body: bytes, content_type: str = "application/json", headers=()
) -> Response:
    """A GET's answer, or for a HEAD the same headers with none of its body."""
    if method == "HEAD":
        return Response(
            status, content_type=content_type, headers=headers, stream=_nothing(), length=len(body)
        )
    return Response(status, body, content_type, headers)


def json_bytes(payload: object) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


async def file(request: Request, pen: AdbPen) -> Response:
    listing = await asyncio.to_thread(pen.listing)
    row = next((item for item in listing["recordings"] if item["id"] == request.rest), None)
    if row is None or not is_name(row["file"]):
        return reply(request.method, 404, json_bytes({"ok": False, "error": "unknown_id"}))
    size = row["bytes"]
    wanted = byte_range(request.headers.get("range"), size)
    headers: list[tuple[str, str]] = [("Accept-Ranges", "bytes")]
    status, length, start = 200, size, 0
    if wanted is not None:
        if wanted == UNSATISFIABLE:
            return reply(
                request.method,
                416,
                json_bytes({"ok": False, "error": "range_not_satisfiable"}),
                headers=[("Content-Range", f"bytes */{size}"), ("Accept-Ranges", "bytes")],
            )
        start, end = wanted
        status, length = 206, end - start + 1
        headers.append(("Content-Range", f"bytes {start}-{end}/{size}"))
    if request.query.get("dl") == "1":
        headers.append(("Content-Disposition", f'attachment; filename="{row["file"]}"'))
    body: Iterator[bytes] = (
        pen.pieces(f"{RECORDINGS}/{row['file']}", start, length)
        if request.method == "GET" and length
        else iter(())
    )
    return Response(
        status,
        content_type="audio/mpeg",
        headers=tuple(headers),
        stream=_threaded(body),
        length=length,
    )


def gate(request: Request) -> Response | None:
    """Answers what no route answers: 405 on a path that has other methods, else 404."""
    on_file = request.path.startswith("/api/file/") and request.method in FILE_METHODS
    if not OWN_HOST.fullmatch(request.headers.get("host", "")):
        return Response(403, json_bytes({"ok": False, "error": "forbidden_host"}))
    if (request.method, request.path) in ROUTES or (on_file and request.path != "/api/file/"):
        return None
    if on_file:
        # `api/file/` names no recording, and the route table's `/*` takes none of it.
        return Response(404, json_bytes({"ok": False, "error": "unknown_id"}))
    allowed = {method for method, path in ROUTES if path == request.path}
    if request.path.startswith("/api/file/"):
        allowed.update(FILE_METHODS)
    if allowed:
        return Response(
            405,
            json_bytes({"ok": False, "error": "method_not_allowed"}),
            headers=(("Allow", ", ".join(sorted(allowed))),),
        )
    return Response(404, json_bytes({"ok": False, "error": "not_found"}))


class ShareRouter(Router):
    """The hub's router with the one header every answer of the share API carries."""

    async def dispatch(self, request: Request) -> Response:
        answered = await super().dispatch(request)
        return replace(answered, headers=(*answered.headers, ("Cache-Control", "no-store")))


def form_id(body: bytes) -> str:
    """`id=<id>` as a browser posts a form."""
    for field in body.decode("utf-8", errors="replace").strip().split("&"):
        name, _, value = field.partition("=")
        if name == "id":
            return value
    return ""


def build_router(pen: AdbPen, page: bytes) -> Router:
    async def handle(request: Request) -> Response:
        what = ROUTES.get((request.method, request.path), "file")
        try:
            if what == "page":
                return reply(request.method, 200, page, "text/html; charset=utf-8")
            if what == "ping":
                return reply(request.method, 200, b'{"ok":true}')
            if what == "list":
                return reply(
                    request.method, 200, json_bytes(await asyncio.to_thread(pen.listing_synced))
                )
            if what == "file":
                return await file(request, pen)
            answer = await asyncio.to_thread(pen.delete, form_id(request.body))
            return reply(request.method, 200, json_bytes(answer))
        except NoRecorder:
            return reply(request.method, 503, json_bytes({"ok": False, "error": "no_recorder"}))
        except PenGone as error:
            log.warning("the pen is gone: %s", error)
            return reply(request.method, 503, json_bytes({"ok": False, "error": "no_pen"}))

    router = ShareRouter(gate)
    for method, path in ROUTES:
        router.add(method, path, handle)
    return router


def page_bytes() -> bytes:
    return resources.files("pen_hub.share").joinpath("index.html").read_bytes()


async def start_server(pen: AdbPen, port: int = 0, page: bytes | None = None) -> HttpServer:
    server = HttpServer(build_router(pen, page if page is not None else page_bytes()))
    await server.start(HOST, port)
    return server


async def _serve(args: argparse.Namespace) -> None:
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    pen = AdbPen(args.adb, args.serial)
    server = await start_server(pen, args.port)
    host, port = server.address
    print(f"pen-hub recorder: http://{host}:{port}/  (pen {pen._serial} over adb)", flush=True)
    if args.open:
        import webbrowser

        webbrowser.open(f"http://{host}:{port}/")
    await stop.wait()
    await server.stop()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m pen_hub.recorder_usb",
        description="The recordings on the pen, in a browser on this computer, over the USB cable.",
    )
    parser.add_argument(
        "--serial",
        default=os.environ.get("SERIAL", SERIAL),
        help="the pen's adb serial (or SERIAL)",
    )
    parser.add_argument(
        "--adb",
        default=os.environ.get("ADB"),
        help="the adb binary (or ADB; else ~/android-sdk/platform-tools/adb)",
    )
    parser.add_argument(
        "--port", type=int, default=PORT, help=f"the port on 127.0.0.1 (default {PORT})"
    )
    parser.add_argument(
        "--open", action="store_true", help="open the page in the browser once it listens"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    try:
        asyncio.run(_serve(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
