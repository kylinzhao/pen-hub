"""The recorder's bridge on the computer: `pen_hub.recorder_usb`.

The real `HttpServer` of the hub answers on 127.0.0.1, with a fake pen in place
of the cable: `AdbPen`'s four ways to the pen are served from a directory, and
`pieces`, which decides what is asked of the cable, is the real one. No test
here starts adb. `tests/test_share_api.py` holds this server and the pen's own
to one contract.
"""

from __future__ import annotations

import asyncio
import http.client
import socket
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from pen_hub import recorder_usb
from pen_hub.recorder_usb import (
    BLOCK,
    AdbPen,
    NoPen,
    NoRecorder,
    PenGone,
    byte_range,
    form_id,
    parse_index,
)

PAGE_BYTES = 4096
# One index line the way the helper leaves it: <id>\t<file>\t<start>\t<dur>\t<bytes>.
DATA = bytes((37 * i + 1) % 256 for i in range(1000))


class FakePen(AdbPen):
    """`AdbPen`'s ways to the pen, served from a directory. `pieces` stays the real one."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.present = True
        self.recorder = True
        self.pulls: list[tuple[int, int]] = []  # (first page, pages) of every block asked for
        self.deleted: list[str] = []
        self.synced = 0
        self.gone_after: int | None = None  # blocks served before the cable is pulled
        self.hold: threading.Event | None = None  # set by a test to let the second block go

    def ping(self) -> None:
        if not self.present:
            raise NoPen("no device")
        if not self.recorder:
            raise NoRecorder("no helper")

    def text(self, path: str) -> str:
        self.ping()
        index = self.home / "index.tsv"
        return index.read_text() if index.is_file() else ""

    def _free(self) -> int:
        return 500 * 1024 * 1024

    def sync(self) -> None:
        self.synced += 1
        self.ping()

    def blocks(self, path: str, page: int, pages: int) -> bytes:
        self.ping()
        if self.gone_after is not None and len(self.pulls) >= self.gone_after:
            raise PenGone("the cable was pulled")
        self.pulls.append((page, pages))
        if self.hold is not None and len(self.pulls) == 2:
            assert self.hold.wait(10), "the test never let the second block go"
        data = (self.home / Path(path).name).read_bytes()
        return data[page * PAGE_BYTES : (page + pages) * PAGE_BYTES]

    def ask_delete(self, ident: str) -> dict:
        self.ping()
        self.deleted.append(ident)
        index = self.home / "index.tsv"
        lines = index.read_text().splitlines(keepends=True)
        kept = [line for line in lines if not line.startswith(f"{ident}\t")]
        if len(kept) == len(lines):
            return {"ok": False, "error": "unknown_id"}
        index.write_text("".join(kept))
        (self.home / f"{ident}.mp3").unlink()
        return {"ok": True, "id": ident}


class Bridge:
    """The hub's HttpServer on 127.0.0.1 with the bridge's routes, on a loop of its own."""

    def __init__(self, pen: AdbPen, *, page: bytes | None = None, port: int = 0) -> None:
        self.pen = pen
        self.base = "/"
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        started = asyncio.run_coroutine_threadsafe(
            recorder_usb.start_server(pen, port, page), self.loop
        )
        self.server = started.result(10)
        self.host, self.port = self.server.address

    def ask(self, method: str, path: str, **request) -> tuple[int, dict, bytes]:
        return ask(self, method, path, **request)

    def stop(self) -> None:
        asyncio.run_coroutine_threadsafe(self.server.stop(), self.loop).result(10)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(5)
        self.loop.close()


def ask(server, method: str, path: str, *, headers=None, body=None) -> tuple[int, dict, bytes]:
    """One request as a browser sends it. Every answer must not be cached."""
    conn = http.client.HTTPConnection(server.host, server.port, timeout=10)
    try:
        conn.request(method, server.base + path, body=body, headers=headers or {})
        response = conn.getresponse()
        got = (
            response.status,
            {name.lower(): value for name, value in response.getheaders()},
            response.read(),
        )
    finally:
        conn.close()
    assert got[1].get("cache-control") == "no-store", got
    return got


def raw(server, request: bytes):
    """The bytes as written, on one connection. The answer, or None when it was closed."""
    sock = socket.create_connection((server.host, server.port), timeout=10)
    try:
        sock.sendall(request)
        response = http.client.HTTPResponse(sock)
        try:
            response.begin()
            return response.status, dict(response.getheaders()), response.read()
        except (ConnectionError, http.client.HTTPException):
            return None
    finally:
        sock.close()


def file(pen: FakePen, ident: str, data: bytes = DATA, *, name: str | None = None) -> None:
    """A finished recording as the helper leaves it: its file and its line, oldest first."""
    name = name or f"{ident}.mp3"
    (pen.home / name).write_bytes(data)
    with (pen.home / "index.tsv").open("a") as index:
        index.write(f"{ident}\t{name}\t1797257453\t{len(data) // 4000}\t{len(data)}\n")


@pytest.fixture
def pen(tmp_path) -> FakePen:
    home = tmp_path / "home"
    home.mkdir()
    return FakePen(home)


@pytest.fixture
def bridge(pen) -> Iterator[Bridge]:
    server = Bridge(pen)
    yield server
    server.stop()


def test_a_recording_arrives_whole_in_blocks_of_at_most_32_kb(bridge):
    pen = bridge.pen
    data = bytes((i * 7 + 3) % 256 for i in range(100_000))
    file(pen, "a", data)

    status, headers, body = bridge.ask("GET", "api/file/a")

    assert (status, body) == (200, data)
    assert headers["content-type"] == "audio/mpeg"
    assert headers["accept-ranges"] == "bytes"
    assert int(headers["content-length"]) == len(data)
    assert pen.pulls == [(0, 8), (8, 8), (16, 8), (24, 1)], "32 KB at a time, then what is left"
    assert all(pages * PAGE_BYTES <= 32_768 for _, pages in pen.pulls), (
        "no pull nears the 50 KB that wedges adbd"
    )


def test_a_range_that_starts_anywhere_reads_only_the_blocks_it_needs(bridge):
    pen = bridge.pen
    file(pen, "a", DATA * 100)

    status, headers, body = bridge.ask("GET", "api/file/a", headers={"Range": "bytes=40000-40999"})

    assert (status, body) == (206, (DATA * 100)[40000:41000])
    assert headers["content-range"] == "bytes 40000-40999/100000"
    assert pen.pulls == [(9, 2)], "two pages: those bytes straddle a page's end"


def test_the_first_bytes_reach_the_client_before_the_last_block_is_read(bridge):
    pen = bridge.pen
    data = bytes(200_000)
    file(pen, "a", data)
    pen.hold = threading.Event()
    conn = http.client.HTTPConnection(bridge.host, bridge.port, timeout=10)
    try:
        conn.request("GET", "/api/file/a")
        response = conn.getresponse()
        try:
            assert response.read(100) == data[:100], "nothing came before the second block"
            assert not pen.hold.is_set(), "the test had not let the second block go"
        finally:
            pen.hold.set()
        assert response.read() == data[100:]
    finally:
        conn.close()
    assert len(pen.pulls) == 7


def test_a_list_first_asks_the_helper_so_a_recording_the_pen_died_inside_is_listed(bridge):
    # That recording has its file and no line; only a call of the helper files it.
    assert bridge.ask("GET", "api/list")[0] == 200

    assert bridge.pen.synced == 1
    assert bridge.ask("GET", "api/ping")[0] == 200
    assert bridge.pen.synced == 1, "only a list pays for the call"


@pytest.mark.parametrize(
    "host", ["evil.example:8792", "pen-hub.test", "127.0.0.1.evil.example", "[::1]:8792"]
)
def test_a_page_that_reaches_the_bridge_under_another_name_is_refused(bridge, host):
    # A name made to resolve to 127.0.0.1 would otherwise read the recordings.
    got = raw(bridge, f"GET /api/list HTTP/1.1\r\nHost: {host}\r\n\r\n".encode())

    assert got is not None
    assert got[0::2] == (403, b'{"ok": false, "error": "forbidden_host"}')


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.1:{port}", "localhost:{port}"])
def test_the_bridge_answers_its_own_addresses(bridge, host):
    target = f"GET /api/ping HTTP/1.1\r\nHost: {host.format(port=bridge.port)}\r\n\r\n"

    assert raw(bridge, target.encode())[0::2] == (200, b'{"ok":true}')


def test_without_a_pen_the_list_says_so_and_so_does_a_pen_without_the_recorder(bridge):
    pen = bridge.pen
    pen.present = False

    assert bridge.ask("GET", "api/list")[0::2] == (503, b'{"ok": false, "error": "no_pen"}')

    pen.present, pen.recorder = True, False
    assert bridge.ask("GET", "api/list")[0::2] == (
        503,
        b'{"ok": false, "error": "no_recorder"}',
    )
    assert bridge.ask("GET", "api/file/a")[0] == 503

    pen.recorder = True
    assert bridge.ask("GET", "api/list")[0] == 200


def test_a_pen_that_leaves_in_the_middle_cuts_the_download_short(bridge):
    pen = bridge.pen
    data = bytes(range(256)) * 800
    file(pen, "a", data)
    pen.gone_after = 3
    conn = http.client.HTTPConnection(bridge.host, bridge.port, timeout=10)
    try:
        conn.request("GET", "/api/file/a")
        response = conn.getresponse()
        assert int(response.getheader("Content-Length")) == len(data)
        with pytest.raises(http.client.IncompleteRead) as cut:
            response.read()
    finally:
        conn.close()

    assert cut.value.partial == data[: 3 * BLOCK], (
        "what came is the file's own start, nothing made up"
    )


def test_a_file_shorter_than_its_line_says_is_not_padded(bridge):
    pen = bridge.pen
    file(pen, "a", DATA * 100)
    (pen.home / "a.mp3").write_bytes(DATA * 2)
    conn = http.client.HTTPConnection(bridge.host, bridge.port, timeout=10)
    try:
        conn.request("GET", "/api/file/a")
        response = conn.getresponse()
        with pytest.raises(http.client.IncompleteRead) as cut:
            response.read()
    finally:
        conn.close()

    assert cut.value.partial == DATA * 2


def test_a_block_is_cut_afresh_so_a_failed_cut_is_never_the_older_block(tmp_path, monkeypatch):
    # The recording is deleted on the pen under a download: dd fails, and what is
    # left on the pen is the block before. It must not come back as this one's.
    pen = AdbPen("/no/such/adb", "pen-1", tmp_path)
    asked = []
    pulled = {}

    def shell(command):
        asked.append(command)
        return ""

    def pull(*args):
        pulled["path"] = args[1]
        Path(args[2]).write_bytes(b"x" * (9 * PAGE_BYTES))

    monkeypatch.setattr(pen, "shell", shell)
    monkeypatch.setattr(pen, "_run", pull)

    with pytest.raises(PenGone, match="more than the block"):
        pen.blocks("/r/a.mp3", 8, 8)

    (command,) = asked
    assert command.startswith(
        f"rm -f {recorder_usb.REMOTE}; dd if=/r/a.mp3 of={recorder_usb.REMOTE} "
    )
    assert "bs=4096 skip=8 count=8" in command
    assert pulled["path"] == recorder_usb.REMOTE

    def gone(*args):
        raise PenGone("adb pull exited with 1")

    monkeypatch.setattr(pen, "_run", gone)
    with pytest.raises(PenGone):
        pen.blocks("/r/a.mp3", 0, 8)


def test_a_pen_that_does_not_say_how_long_the_index_is_has_rather_gone(tmp_path, monkeypatch):
    pen = AdbPen("/no/such/adb", "pen-1", tmp_path)
    monkeypatch.setattr(pen, "shell", lambda command: "error: closed\n")

    with pytest.raises(PenGone, match="how long"):
        pen.listing()


def test_delete_passes_the_id_to_the_pen_and_answers_what_it_answered(bridge):
    pen = bridge.pen
    file(pen, "a")
    file(pen, "b")

    assert bridge.ask("POST", "api/delete", body=b"id=b")[0::2] == (200, b'{"ok": true, "id": "b"}')
    assert bridge.ask("POST", "api/delete", body=b"id=no-such-recording")[0::2] == (
        200,
        b'{"ok": false, "error": "unknown_id"}',
    )
    assert bridge.ask("POST", "api/delete", body=b"id=../index.tsv")[0::2] == (
        200,
        b'{"ok": false, "error": "unknown_id"}',
    )
    assert pen.deleted == ["b", "no-such-recording"], (
        "an id with a path in it never reaches the pen"
    )
    assert [row["id"] for row in pen.listing()["recordings"]] == ["a"]


def test_an_index_line_that_is_not_ours_is_skipped_and_a_file_is_opened_by_its_line(bridge):
    pen = bridge.pen
    file(pen, "a1", DATA, name="under another name.mp3")
    (pen.home / "unlisted.mp3").write_bytes(b"u" * 50)
    with (pen.home / "index.tsv").open("a") as index:
        index.write("a\tline\twith\tsix\tfields\tinstead\n")
        index.write("bad\t../page.html\t0\t0\t0\n")

    assert bridge.ask("GET", "api/file/a1")[2] == DATA
    for ident in ["unlisted", "a1.mp3", "bad", ""]:
        assert bridge.ask("GET", f"api/file/{ident}")[0::2] == (
            404,
            b'{"ok": false, "error": "unknown_id"}',
        ), ident
    assert [row["id"] for row in pen.listing()["recordings"]] == ["a1"]


def test_the_server_binds_127_0_0_1_only(bridge):
    assert (bridge.host, recorder_usb.HOST) == ("127.0.0.1", "127.0.0.1")
    assert bridge.port != 0


def test_help_names_the_serial_the_adb_binary_and_the_port(capsys):
    with pytest.raises(SystemExit) as done:
        recorder_usb.main(["--help"])

    said = capsys.readouterr().out
    assert done.value.code == 0
    for word in ["--serial", "--adb", "--port"]:
        assert word in said


def test_byte_range_follows_the_contract():
    n = 1000
    assert byte_range(None, n) is None
    assert byte_range("bytes=0-1", n) == (0, 1)
    assert byte_range("bytes=7-", n) == (7, 999)
    assert byte_range("bytes=-4", n) == (996, 999)
    assert byte_range("bytes=-4000", n) == (0, 999)
    assert byte_range("bytes=4-99999", n) == (4, 999)
    assert byte_range("bytes=-0", n) == recorder_usb.UNSATISFIABLE
    assert byte_range("bytes=1000-", n) == recorder_usb.UNSATISFIABLE
    assert byte_range("Bytes=0-1", n) == (0, 1), "the unit is spelled any way"
    for ignored in ["bytes=0-1,4-5", "bytes=abc", "bytes=5-2", "bytes=", "items=0-1", "bytes=-x"]:
        assert byte_range(ignored, n) is None, ignored
    for header in ["bytes=0-", "bytes=-5", "bytes=0-0"]:
        assert byte_range(header, 0) == recorder_usb.UNSATISFIABLE, header


def test_the_index_is_read_oldest_first_and_only_what_is_a_line():
    text = (
        "20261214T221053\t20261214T221053.mp3\t1797257453\t366\t1468800\r\n"
        "a\tline\twith\tsix\tfields\tinstead\n"
        "bad\t../page.html\t0\t0\t0\n"
        "20261214T221400\tunder another name.mp3\t1797257660\t12\t48000\n"
    )

    rows = parse_index(text)

    assert [(row.id, row.file) for row in rows] == [
        ("20261214T221053", "20261214T221053.mp3"),
        ("20261214T221400", "under another name.mp3"),
    ], "oldest first, spaces in a name are fine, a slash is not"
    assert rows[0].json() == {
        "id": "20261214T221053",
        "file": "20261214T221053.mp3",
        "t": 1797257453,
        "dur": 366,
        "bytes": 1468800,
    }


def test_a_form_body_gives_its_id():
    assert form_id(b"id=20261214T221053") == "20261214T221053"
    assert form_id(b"id=") == ""
    assert form_id(b"other=a") == ""
    assert form_id(b"") == ""


def test_every_adb_call_runs_with_no_stdin_and_a_timeout(monkeypatch, tmp_path):
    calls = []

    def fake_run(*args, **kwargs):
        calls.append(kwargs)
        said = b"device\n" if args[0][3] == "get-state" else b"yes\n"
        return subprocess.CompletedProcess(args[0], 0, said, b"")

    monkeypatch.setattr(recorder_usb.subprocess, "run", fake_run)

    AdbPen("/no/such/adb", "pen-1", tmp_path).ping()

    assert len(calls) == 2
    for kwargs in calls:
        assert kwargs["stdin"] == subprocess.DEVNULL, "a piped stdin makes the pen's shell a pty"
        assert kwargs["timeout"] == recorder_usb.ADB_TIMEOUT_S, (
            "a wedged adbd blocks its client forever"
        )
