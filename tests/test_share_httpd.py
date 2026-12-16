"""The pen's share server: `pen-unified/share_httpd.c` as `sharehttpd`.

The phone opens a hotspot, the pen joins it, and the phone's browser plays and
downloads the recordings on the pen. The pen has no web server, so `sharehttpd`
is one static aarch64 program. Nothing of it can run on the pen from here, so
`docs/research/recorder.md` §4 is checked against the same source built on this
Mac with `cc -DPT_HOST`, where libc's socket and file calls sit behind the same
names as the pen's system calls. The helper's `rec.id` and `rec.pid` are read
from `WORK`, the way the helper reads its own paths.
"""

from __future__ import annotations

import http.client
import json
import os
import select
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path
from unittest.mock import ANY

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
SOURCE = UNIFIED / "share_httpd.c"
TOKEN = "482913"
PAGE = '<!doctype html><html lang="zh"><title>录音</title><p>传到手机</p></html>\n'.encode()
DATA = bytes((37 * i + 1) % 256 for i in range(1000))
N = len(DATA)
CLOSED = ("no-store", "close")
UNKNOWN_ID = b'{"ok":false,"error":"unknown_id"}'
NOT_FOUND = b'{"ok":false,"error":"not_found"}'
RIGHT = ["127.0.0.1", "8080", TOKEN, "recordings", "page.html"]


@pytest.fixture(scope="session")
def host_build(tmp_path_factory):
    build = tmp_path_factory.mktemp("sharehttpd")
    program = build / "sharehttpd"
    built = subprocess.run(
        ["cc", "-DPT_HOST", "-O2", "-Wall", "-Wextra", "-o", str(program), str(SOURCE)],
        capture_output=True,
        text=True,
    )
    assert built.returncode == 0, built.stderr
    assert built.stderr == "", "the host build is warning-free"
    return program


class Server:
    def __init__(self, program, home, *, port=None, idle=None, argv=None, index=0):
        self.port = port or free_port()
        self.recordings = home / f"recordings{index}"
        self.work = home / f"work{index}"
        for directory in (self.recordings, self.work):
            directory.mkdir(exist_ok=True)
        page = home / "page.html"
        page.write_bytes(PAGE)
        command = [
            str(program),
            "127.0.0.1",
            str(self.port),
            TOKEN,
            str(self.recordings),
            str(page),
        ]
        command += [] if idle is None else [str(idle)]
        self.proc = subprocess.Popen(
            [str(program), *argv] if argv is not None else command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**os.environ, "WORK": str(self.work)},
        )

    def url(self, path=""):
        return f"/{TOKEN}/{path}"

    def ask(self, method, path, **request):
        return answer(self, method, self.url(path), **request)

    def running(self):
        return self.proc.poll() is None

    def wait_ready(self, timeout=5.0):
        limit = time.monotonic() + timeout
        while time.monotonic() < limit:
            if not self.running():
                raise AssertionError(f"sharehttpd exited with {self.proc.returncode}")
            try:
                if self.ask("GET", "api/ping")[0] == 200:
                    return
            except (OSError, http.client.HTTPException):
                time.sleep(0.02)
        raise AssertionError("sharehttpd did not answer in time")

    def output(self):
        out, err = self.proc.communicate(timeout=10)
        return out + err

    def stop(self):
        if self.running():
            self.proc.kill()
        self.proc.communicate()


@pytest.fixture
def launch(tmp_path):
    started = []

    def start(program, **options):
        share = Server(program, tmp_path, index=len(started), **options)
        started.append(share)
        return share

    yield start
    for share in started:
        share.stop()


@pytest.fixture
def server(launch, host_build):
    share = launch(host_build)
    share.wait_ready()
    return share


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def answer(share, method, target, *, headers=None, body=None):
    """One request as a browser sends it. Every answer must close and must not cache."""
    conn = http.client.HTTPConnection("127.0.0.1", share.port, timeout=10)
    try:
        conn.request(method, target, body=body, headers=headers or {})
        response = conn.getresponse()
        got = (
            response.status,
            {name.lower(): value for name, value in response.getheaders()},
            response.read(),
        )
    finally:
        conn.close()
    assert (got[1].get("cache-control"), got[1].get("connection")) == CLOSED, got
    return got


def raw(share, request):
    """Sends the bytes as written. The answer, or None when the server closed."""
    sock = socket.create_connection(("127.0.0.1", share.port), timeout=10)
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


def add_recording(recordings, ident, data, *, start=0, name=None):
    """One finished recording as the helper leaves it: its file and its line, oldest first."""
    name = name or f"{ident}.mp3"
    (recordings / name).write_bytes(data)
    with (recordings / "index.tsv").open("a") as index:
        index.write(f"{ident}\t{name}\t{start}\t{len(data) // 4000}\t{len(data)}\n")


def lines(recordings):
    return (recordings / "index.tsv").read_text().splitlines(keepends=True)


def test_the_page_is_the_file_it_was_given(server):
    status, headers, body = server.ask("GET", "")

    assert (status, body) == (200, PAGE)
    assert headers["content-type"] == "text/html; charset=utf-8"
    assert int(headers["content-length"]) == len(PAGE)


def test_ping_answers_ok(server):
    status, headers, body = server.ask("GET", "api/ping")

    assert (status, body) == (200, b'{"ok":true}')
    assert headers["content-type"] == "application/json"


@pytest.mark.parametrize("path", ["", "api/file/a"])
def test_head_answers_the_headers_of_get_and_no_body(server, path):
    add_recording(server.recordings, "a", DATA)
    status, headers, body = server.ask("GET", path)
    head_status, head_headers, head_body = server.ask("HEAD", path)

    assert (status, head_status, head_body) == (200, 200, b"")
    assert head_headers == headers
    assert int(headers["content-length"]) == len(body)


def test_head_of_the_list_names_its_length_and_sends_no_body(server):
    status, headers, body = server.ask("HEAD", "api/list")

    assert (status, body) == (200, b"")
    assert headers["content-type"] == "application/json"
    assert int(headers["content-length"]) > 0


def test_the_list_is_newest_first_with_the_newest_200_and_the_whole_count(server):
    sizes = {f"r{i:04d}": 64 + i for i in range(205)}
    for ident, size in sizes.items():
        add_recording(server.recordings, ident, bytes(size), start=1_797_257_000)
    with (server.recordings / "index.tsv").open("a") as index:
        index.write("a\tline\twith\tsix\tfields\tinstead\n")

    status, _, body = server.ask("GET", "api/list")
    got = json.loads(body)

    assert status == 200
    assert got["count"] == 205, "the whole number, not the 200 it sends"
    assert got["total_bytes"] == sum(sizes.values())
    assert isinstance(got["free"], int) and got["free"] > 0
    assert [row["id"] for row in got["recordings"]] == [f"r{i:04d}" for i in range(204, 4, -1)]
    assert got["recordings"][0] == {
        "id": "r0204",
        "file": "r0204.mp3",
        "t": 1_797_257_000,
        "dur": (64 + 204) // 4000,
        "bytes": 64 + 204,
    }


def test_the_list_of_nothing_is_empty(server):
    assert json.loads(server.ask("GET", "api/list")[2]) == {
        "ok": True,
        "count": 0,
        "total_bytes": 0,
        "free": ANY,
        "recordings": [],
    }


def test_free_is_null_when_the_server_cannot_know_it(launch, host_build):
    share = launch(host_build)
    share.wait_ready()
    shutil.rmtree(share.recordings)

    got = json.loads(share.ask("GET", "api/list")[2])

    assert got["count"] == 0 and got["free"] is None


def test_a_file_is_sent_whole_with_the_headers_a_player_needs(server):
    data = bytes((i * 7 + 3) % 256 for i in range(300_000))
    add_recording(server.recordings, "a", data)

    status, headers, body = server.ask("GET", "api/file/a")

    assert (status, body) == (200, data)
    assert headers["content-type"] == "audio/mpeg"
    assert headers["accept-ranges"] == "bytes"
    assert int(headers["content-length"]) == len(data)
    assert "content-range" not in headers
    assert "content-disposition" not in headers
    assert sorted(os.listdir(server.recordings)) == ["a.mp3", "index.tsv"], "nothing is written"


def test_a_file_opens_only_by_the_name_in_its_line(server):
    named = bytes(range(200))
    add_recording(server.recordings, "a1", named, name="under another name.mp3")
    (server.recordings / "unlisted.mp3").write_bytes(b"u" * 50)
    with (server.recordings / "index.tsv").open("a") as index:
        index.write("bad\t../page.html\t0\t0\t0\n")

    assert server.ask("GET", "api/file/a1")[2] == named
    for ident in [
        "unlisted",
        "unlisted.mp3",
        "a1.mp3",
        "..%2Funlisted.mp3",
        "../page.html",
        "bad",
        "",
    ]:
        status, _, body = server.ask("GET", f"api/file/{ident}")
        assert (status, body) == (404, UNKNOWN_ID), ident


@pytest.mark.parametrize(
    ("header", "status", "piece", "content_range"),
    [
        ("bytes=0-1", 206, DATA[:2], f"bytes 0-1/{N}"),
        ("bytes=2-5", 206, DATA[2:6], f"bytes 2-5/{N}"),
        (f"bytes={N - 1}-{N - 1}", 206, DATA[-1:], f"bytes {N - 1}-{N - 1}/{N}"),
        ("bytes=7-", 206, DATA[7:], f"bytes 7-{N - 1}/{N}"),
        ("bytes=-4", 206, DATA[-4:], f"bytes {N - 4}-{N - 1}/{N}"),
        ("bytes=-4000", 206, DATA, f"bytes 0-{N - 1}/{N}"),
        ("bytes=4-99999", 206, DATA[4:], f"bytes 4-{N - 1}/{N}"),
        ("bytes=-0", 416, None, f"bytes */{N}"),
        (f"bytes={N}-", 416, None, f"bytes */{N}"),
        ("bytes=1500-1600", 416, None, f"bytes */{N}"),
        ("bytes=0-1,4-5", 200, DATA, None),
        ("bytes=abc", 200, DATA, None),
        ("bytes=5-2", 200, DATA, None),
        ("bytes=", 200, DATA, None),
        ("items=0-1", 200, DATA, None),
    ],
)
def test_a_range_gets_exactly_those_bytes(server, header, status, piece, content_range):
    add_recording(server.recordings, "a", DATA)

    got_status, headers, body = server.ask("GET", "api/file/a", headers={"Range": header})

    assert got_status == status, body
    assert headers.get("content-range") == content_range
    assert headers["accept-ranges"] == "bytes"
    if status == 206:
        assert body == piece
        assert int(headers["content-length"]) == len(piece)
    elif status == 200:
        assert body == DATA


def test_an_empty_file_is_sent_whole_and_refuses_every_range(server):
    add_recording(server.recordings, "empty", b"")

    status, headers, body = server.ask("GET", "api/file/empty")
    assert (status, body) == (200, b"")
    assert headers["content-length"] == "0"

    for header in ["bytes=0-", "bytes=-5", "bytes=0-0"]:
        status, headers, _ = server.ask("GET", "api/file/empty", headers={"Range": header})
        assert (status, headers.get("content-range")) == (416, "bytes */0"), header


def test_head_of_a_range_answers_its_headers_and_no_body(server):
    add_recording(server.recordings, "a", DATA)

    status, headers, body = server.ask("HEAD", "api/file/a", headers={"Range": "bytes=10-19"})

    assert (status, body) == (206, b"")
    assert headers["content-range"] == f"bytes 10-19/{N}"
    assert headers["content-length"] == "10"


def test_a_download_names_the_file_of_its_line(server):
    add_recording(server.recordings, "a1", DATA, name="under another name.mp3")

    headers = server.ask("GET", "api/file/a1?dl=1")[1]
    quiet = server.ask("GET", "api/file/a1?dl=0")[1]
    plain = server.ask("GET", "api/file/a1")[1]

    assert headers["content-disposition"] == 'attachment; filename="under another name.mp3"'
    assert "content-disposition" not in quiet
    assert "content-disposition" not in plain


def test_an_unknown_id_is_404(server):
    add_recording(server.recordings, "a", DATA)
    (server.recordings / "a.mp3").unlink()

    for ident in ["no-such-recording", "a"]:
        assert server.ask("GET", f"api/file/{ident}")[0::2] == (404, UNKNOWN_ID), ident
        assert server.ask("HEAD", f"api/file/{ident}")[0] == 404


def test_delete_removes_the_file_and_the_line_and_leaves_the_rest(server):
    add_recording(server.recordings, "a", DATA)
    add_recording(server.recordings, "b", DATA[:100])
    add_recording(server.recordings, "c", DATA[:50])
    before = lines(server.recordings)

    status, _, body = server.ask("POST", "api/delete", body=b"id=b\n")

    assert (status, json.loads(body)) == (200, {"ok": True, "id": "b"})
    assert lines(server.recordings) == [before[0], before[2]]
    assert sorted(os.listdir(server.recordings)) == ["a.mp3", "c.mp3", "index.lock", "index.tsv"]
    assert server.ask("GET", "api/file/b")[0] == 404
    listed = json.loads(server.ask("GET", "api/list")[2])["recordings"]
    assert [row["id"] for row in listed] == ["c", "a"]


@pytest.mark.parametrize("body", [b"id=no-such-recording", b"id=", b"other=a", b""])
def test_delete_refuses_an_id_that_does_not_exist(server, body):
    add_recording(server.recordings, "a", DATA)
    before = lines(server.recordings)

    status, _, got = server.ask("POST", "api/delete", body=body)

    assert (status, json.loads(got)) == (200, {"ok": False, "error": "unknown_id"})
    assert lines(server.recordings) == before
    assert (server.recordings / "a.mp3").read_bytes() == DATA


@pytest.mark.parametrize("pid_file", [True, False], ids=["pids alive", "no pid file"])
def test_delete_refuses_the_recording_that_runs(server, pid_file):
    add_recording(server.recordings, "live", DATA)
    before = lines(server.recordings)
    pipeline = subprocess.Popen(["sleep", "30"])
    try:
        (server.work / "rec.id").write_text("live\n")
        if pid_file:
            (server.work / "rec.pid").write_text(f"{os.getpid()}\n{pipeline.pid}\n")

        status, _, got = server.ask("POST", "api/delete", body=b"id=live")
    finally:
        pipeline.kill()
        pipeline.wait()

    assert (status, json.loads(got)) == (200, {"ok": False, "error": "recording"})
    assert lines(server.recordings) == before
    assert (server.recordings / "live.mp3").read_bytes() == DATA


def test_delete_takes_the_recording_a_dead_helper_still_names(server):
    dead = subprocess.Popen(["true"])
    dead.wait()
    add_recording(server.recordings, "stale", DATA)
    (server.work / "rec.id").write_text("stale\n")
    (server.work / "rec.pid").write_text(f"{dead.pid}\n")

    status, _, got = server.ask("POST", "api/delete", body=b"id=stale")

    assert (status, json.loads(got)) == (200, {"ok": True, "id": "stale"})
    assert not (server.recordings / "stale.mp3").exists()


def test_a_running_recording_protects_only_its_own_id(server):
    pipeline = subprocess.Popen(["sleep", "30"])
    try:
        add_recording(server.recordings, "done", DATA)
        (server.work / "rec.id").write_text("running\n")
        (server.work / "rec.pid").write_text(f"{pipeline.pid}\n")

        status, _, got = server.ask("POST", "api/delete", body=b"id=done")
    finally:
        pipeline.kill()
        pipeline.wait()

    assert (status, json.loads(got)) == (200, {"ok": True, "id": "done"})


def test_a_body_over_512_bytes_is_refused(server):
    request = (
        f"POST /{TOKEN}/api/delete HTTP/1.1\r\nContent-Length: 600\r\n\r\n".encode() + b"x" * 600
    )

    assert raw(server, request)[0] == 413


@pytest.mark.parametrize(
    ("method", "path", "allow"),
    [
        ("POST", "api/ping", "GET, HEAD"),
        ("POST", "", "GET, HEAD"),
        ("PUT", "api/list", "GET, HEAD"),
        ("OPTIONS", "api/file/a", "GET, HEAD"),
        ("GET", "api/delete", "POST"),
        ("HEAD", "api/delete", "POST"),
    ],
)
def test_another_method_on_a_known_path_is_405_with_allow(server, method, path, allow):
    status, headers, body = server.ask(method, path)

    assert status == 405
    assert headers["allow"] == allow
    if method != "HEAD":  # a HEAD never carries a body, whatever the server would say
        assert json.loads(body) == {"ok": False, "error": "method_not_allowed"}


@pytest.mark.parametrize(
    "path",
    ["api/ping/", "api/nope", "api/file", "API/ping", "favicon.ico", "api/delete/x"],
)
def test_any_other_path_under_the_token_is_404_at_once(server, path):
    began = time.monotonic()

    status, _, body = server.ask("GET", path)

    assert (status, body) == (404, NOT_FOUND)
    assert time.monotonic() - began < 0.9


@pytest.mark.parametrize("target", ["/", "/api/ping", f"/{TOKEN}", f"/{TOKEN}x/api/ping"])
def test_a_path_outside_the_token_is_404_after_about_a_second(server, target):
    began = time.monotonic()

    status, _, body = answer(server, "GET", target)
    elapsed = time.monotonic() - began

    assert (status, body) == (404, NOT_FOUND)
    assert 0.9 <= elapsed < 3


def test_a_request_whose_headers_never_end_is_dropped_and_the_server_lives_on(server):
    began = time.monotonic()
    closed = None
    sock = socket.create_connection(("127.0.0.1", server.port), timeout=10)
    try:
        sock.sendall(f"GET /{TOKEN}/api/ping HTTP/1.1\r\nHost: pen\r\n".encode())
        while closed is None and time.monotonic() - began < 9:
            try:
                sock.sendall(b"X-Slow: 1\r\n")
                if select.select([sock], [], [], 0.25)[0] and sock.recv(1024) == b"":
                    closed = time.monotonic() - began
            except OSError:
                closed = time.monotonic() - began
    finally:
        sock.close()

    assert closed is not None and 4.5 <= closed <= 8, "dropped at five seconds"
    assert server.ask("GET", "api/ping")[0] == 200


def test_a_request_head_under_8_kb_is_served(server):
    head = f"GET /{TOKEN}/api/ping HTTP/1.1\r\nHost: pen\r\nX-Pad: ".encode()

    got = raw(server, head + b"a" * 8100 + b"\r\n\r\n")

    assert got is not None and got[0] == 200


def test_a_request_head_over_8_kb_is_refused_and_the_next_one_is_served(server):
    head = f"GET /{TOKEN}/api/ping HTTP/1.1\r\nHost: pen\r\nX-Pad: ".encode()

    got = raw(server, head + b"a" * 9000 + b"\r\n\r\n")

    assert got is None or got[0] == 431, "a closed connection or 431"
    assert server.ask("GET", "api/ping")[0] == 200


@pytest.mark.parametrize(
    ("wire", "status"),
    [
        (f"GET /{TOKEN}/api/ping HTTP/1.0\r\n\r\n".encode(), 200),
        (f"GET /{TOKEN}/api/ping HTTP/1.1\nHost: pen\n\n".encode(), 200),
        (b"GARBAGE\r\n\r\n", 400),
        (b"GET /\r\n\r\n", 400),
        (b"GET HTTP/1.1\r\n\r\n", 400),
    ],
)
def test_requests_as_other_clients_write_them(server, wire, status):
    got = raw(server, wire)

    assert got is not None and got[0] == status, got


def test_a_header_name_in_lower_case_is_read(server):
    add_recording(server.recordings, "a", DATA)
    wire = f"GET /{TOKEN}/api/file/a HTTP/1.1\r\nHost: pen\r\nrange: bytes=5-9\r\n\r\n"

    got = raw(server, wire.encode())

    assert got is not None and got[0::2] == (206, DATA[5:10])


def test_it_exits_after_the_idle_time_with_no_connection(launch, host_build):
    share = launch(host_build, idle=2)
    share.wait_ready()
    for _ in range(3):
        time.sleep(1.2)
        assert share.running()
        assert share.ask("GET", "api/ping")[0] == 200
    last = time.monotonic()

    assert share.proc.wait(10) == 0
    assert time.monotonic() - last >= 1.5, "not before the idle time has passed"
    assert share.output() == b"", "it prints nothing"


def test_it_stays_while_a_child_still_serves(launch, host_build):
    share = launch(host_build, idle=2)
    share.wait_ready()
    sock = socket.create_connection(("127.0.0.1", share.port), timeout=10)
    try:
        sock.sendall(f"GET /{TOKEN}/api/ping HTTP/1.1\r\nHost: pen\r\n".encode())
        time.sleep(3)
        assert share.running(), "a child that waits for its request keeps the server up"
        sock.sendall(b"\r\n")
        response = http.client.HTTPResponse(sock)
        response.begin()
        assert (response.status, response.read()) == (200, b'{"ok":true}')
    finally:
        sock.close()

    assert share.proc.wait(10) == 0


def test_sigterm_exits_0_and_prints_nothing(launch, host_build):
    share = launch(host_build)
    share.wait_ready()

    share.proc.send_signal(signal.SIGTERM)

    assert share.proc.wait(5) == 0
    assert share.output() == b""


def test_it_exits_1_when_the_port_is_taken(launch, host_build):
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen(1)
        share = launch(host_build, port=taken.getsockname()[1])

        assert share.proc.wait(5) == 1
        assert share.output() == b""


@pytest.mark.parametrize(
    "argv",
    [
        [],
        RIGHT[:4],
        RIGHT + ["2", "extra"],
        ["300.1.1.1", *RIGHT[1:]],
        ["localhost", *RIGHT[1:]],
        [*RIGHT[:1], "0", *RIGHT[2:]],
        [*RIGHT[:1], "65536", *RIGHT[2:]],
        [*RIGHT[:1], "http", *RIGHT[2:]],
        [*RIGHT[:2], "", *RIGHT[3:]],
        [*RIGHT[:2], "a/b", *RIGHT[3:]],
        [*RIGHT[:2], "4829 13", *RIGHT[3:]],
        [*RIGHT, "0"],
        [*RIGHT, "soon"],
    ],
)
def test_a_wrong_command_line_exits_2(launch, host_build, argv):
    share = launch(host_build, argv=argv)

    assert share.proc.wait(5) == 2
    assert share.output() == b""


def test_a_second_start_on_the_same_port_is_refused_while_the_first_runs(
    server, launch, host_build
):
    second = launch(host_build, port=server.port)

    assert second.proc.wait(5) == 1
    assert second.output() == b""
    assert server.running()
    assert server.ask("GET", "api/ping")[0] == 200


def test_it_starts_again_on_the_port_right_after_the_one_before_stopped(launch, host_build):
    first = launch(host_build)
    first.wait_ready()
    add_recording(first.recordings, "a", DATA)
    assert first.ask("GET", "api/file/a")[0] == 200
    first.proc.send_signal(signal.SIGTERM)
    assert first.proc.wait(5) == 0

    again = launch(host_build, port=first.port)
    again.wait_ready()

    assert again.ask("GET", "api/ping")[0] == 200


BINARY = UNIFIED / "sharehttpd"


def test_the_pen_binary_is_an_aarch64_linux_program_under_the_cable_limit():
    binary = BINARY.read_bytes()
    head = binary[:20]

    assert head[:4] == b"\x7fELF" and head[4] == 2, "64-bit ELF"
    assert int.from_bytes(head[18:20], "little") == 183, "EM_AARCH64"
    assert int.from_bytes(head[16:18], "little") == 2, "ET_EXEC, a program of its own"
    assert len(binary) <= 49_152, "the cable takes one file of at most 49 KB"


@pytest.mark.skipif(
    not (shutil.which("clang") and list((Path.home() / ".rustup").rglob("rust-lld"))),
    reason="needs Apple clang and rust-lld, the toolchain the pen binary is built with",
)
def test_the_committed_binary_is_what_the_committed_source_builds(tmp_path):
    for name in ["share_httpd.c", "share_build.sh"]:
        shutil.copy(UNIFIED / name, tmp_path / name)
    built = subprocess.run(
        ["bash", str(tmp_path / "share_build.sh")], capture_output=True, text=True, check=True
    )

    assert "ELF 64-bit LSB executable, ARM aarch64" in built.stdout
    assert (tmp_path / "sharehttpd").read_bytes() == BINARY.read_bytes()


def test_a_number_too_long_to_be_one_is_not_a_recording(server):
    add_recording(server.recordings, "a", DATA, start=1)
    with (server.recordings / "index.tsv").open("a") as index:
        index.write(f"long\tlong.mp3\t{'9' * 30}\t1\t{len(DATA)}\n")

    status, _, body = server.ask("GET", "api/list")

    assert status == 200
    assert [row["id"] for row in json.loads(body)["recordings"]] == ["a"]


def test_a_file_with_the_longest_name_is_sent_and_named_whole(server):
    name = "n" * 251 + ".mp3"
    add_recording(server.recordings, "a1", DATA, name=name)

    status, headers, body = server.ask("GET", "api/file/a1?dl=1")

    assert (status, body) == (200, DATA)
    assert headers["content-disposition"] == f'attachment; filename="{name}"'


def test_a_range_with_a_start_no_file_could_have_is_refused(server):
    add_recording(server.recordings, "a", DATA)

    assert server.ask("GET", "api/file/a", headers={"Range": f"bytes={'9' * 30}-"})[0] == 416
    status, headers, body = server.ask("GET", "api/file/a", headers={"Range": f"bytes=-{'9' * 30}"})
    assert (status, body) == (206, DATA)
    assert headers["content-range"] == f"bytes 0-{N - 1}/{N}"


def test_no_more_than_twelve_are_served_at_once_and_the_server_lives(launch, host_build):
    share = launch(host_build)
    share.wait_ready()
    add_recording(share.recordings, "a", DATA)
    held = []
    try:
        for _ in range(12):  # twelve heads that never end hold twelve children
            sock = socket.create_connection(("127.0.0.1", share.port), timeout=10)
            sock.sendall(f"GET /{TOKEN}/api/ping HTTP/1.1\r\nHost: pen\r\n".encode())
            held.append(sock)
        time.sleep(0.3)
        thirteenth = f"GET /{TOKEN}/api/ping HTTP/1.1\r\nHost: pen\r\n\r\n".encode()
        began = time.monotonic()

        try:
            got = raw(share, thirteenth)
        except ConnectionError:
            got = None  # closed with the request unread: a reset, which is a close
        assert got is None, "the thirteenth connection is closed, not answered"
        assert time.monotonic() - began < 0.9
    finally:
        for sock in held:
            sock.close()

    assert share.running()
    for _ in range(30):  # the twelve are gathered as they end, not a second later
        try:
            if share.ask("GET", "api/ping")[0] == 200:
                break
        except (ConnectionError, http.client.HTTPException):
            time.sleep(0.05)
    else:
        pytest.fail("not back to serving once the twelve are gone")


def test_a_transfer_nobody_reads_is_given_up_and_the_other_places_stay(tmp_path):
    # A phone that falls asleep mid-file. On the pen nothing is taken for thirty
    # seconds before the place is given back; this build gives up after two.
    quick = tmp_path / "sharehttpd-quick"
    built = subprocess.run(
        [
            "cc",
            "-DPT_HOST",
            "-DSTALL_SECONDS=2",
            "-O2",
            "-Wall",
            "-Wextra",
            "-o",
            str(quick),
            str(SOURCE),
        ],
        capture_output=True,
        text=True,
    )
    assert built.returncode == 0 and built.stderr == "", built.stderr
    share = Server(quick, tmp_path, idle=3)
    try:
        share.wait_ready()
        add_recording(share.recordings, "big", bytes(6 * 1024 * 1024))
        stalled = socket.socket()
        stalled.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        stalled.connect(("127.0.0.1", share.port))
        stalled.sendall(f"GET /{TOKEN}/api/file/big HTTP/1.1\r\nHost: pen\r\n\r\n".encode())
        time.sleep(1.0)

        assert share.ask("GET", "api/ping")[0] == 200, "the stalled transfer holds one place only"
        assert share.proc.wait(20) == 0, (
            "the stalled child gave up, and then the idle rule ended it"
        )
        assert share.output() == b""
    finally:
        stalled.close()
        share.stop()
