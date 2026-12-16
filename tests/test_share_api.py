"""One share API, two servers: the pen's `sharehttpd` and the computer's bridge.

The owner's phone reaches the recordings through the server on the pen, and the
computer reaches them through `pen_hub.recorder_usb` over the cable. Both answer
the table of `docs/research/recorder.md` section 4, and the one page
(`pen_hub/share/index.html`) works under either. So every row of that table is
checked here once, against both: `bridge` is the hub's HttpServer on 127.0.0.1
with a fake pen, `pen` is `pen-unified/share_httpd.c` built on this Mac, skipped
until that source exists. What belongs to one of them alone (the token, the idle
exit, the cable) is in `test_share_httpd.py` and `test_recorder_usb.py`.
"""

from __future__ import annotations

import json
import time
from collections import namedtuple
from pathlib import Path

import pytest

from pen_hub import recorder_usb
from tests.test_recorder_usb import DATA, Bridge, FakePen
from tests.test_share_httpd import (  # noqa: F401 (host_build is a fixture here too)
    TOKEN,
    Server,
    host_build,
    raw,
)

# The same mistake in each server's hand: the pen packs its JSON, the hub's door
# writes a space after every comma.
WORDS = {
    "bridge": namedtuple("Words", "unknown_id not_found not_allowed")(
        b'{"ok": false, "error": "unknown_id"}',
        b'{"ok": false, "error": "not_found"}',
        b'{"ok": false, "error": "method_not_allowed"}',
    ),
    "pen": namedtuple("Words", "unknown_id not_found not_allowed")(
        b'{"ok":false,"error":"unknown_id"}',
        b'{"ok":false,"error":"not_found"}',
        b'{"ok":false,"error":"method_not_allowed"}',
    ),
}
N = len(DATA)
SOURCE = Path(__file__).resolve().parents[1] / "pen-unified" / "share_httpd.c"


@pytest.fixture(params=["bridge", "pen"])
def share(request, tmp_path):
    """A running server with an empty recordings directory. `.ask(method, path)` speaks to it."""
    if request.param == "bridge":
        home = tmp_path / "home"
        home.mkdir()
        server = Bridge(FakePen(home))
        server.recordings = home
        yield server
        server.stop()
        return
    if not SOURCE.is_file():
        pytest.skip("pen-unified/share_httpd.c is not there yet")
    server = Server(request.getfixturevalue("host_build"), tmp_path)
    server.base, server.host = f"/{TOKEN}/", "127.0.0.1"
    # The pen reads its page from a file at every request: give it the real one.
    (tmp_path / "page.html").write_bytes(recorder_usb.page_bytes())
    try:
        server.wait_ready()
        yield server
    finally:
        server.stop()


def words(share) -> namedtuple:
    return WORDS["bridge" if hasattr(share, "pen") else "pen"]


def add(share, ident: str, data: bytes, *, name: str | None = None) -> None:
    """A finished recording as the helper leaves it: its file and its line, oldest first."""
    name = name or f"{ident}.mp3"
    (share.recordings / name).write_bytes(data)
    with (share.recordings / "index.tsv").open("a") as index:
        index.write(f"{ident}\t{name}\t1797257453\t{len(data) // 4000}\t{len(data)}\n")


def test_the_base_path_is_the_one_page(share):
    status, headers, body = share.ask("GET", "")
    head_status, head_headers, head_body = share.ask("HEAD", "")

    assert (status, head_status, head_body) == (200, 200, b"")
    assert "录音笔" in body.decode("utf-8") and "api/list" in body.decode("utf-8")
    assert headers["content-type"] == "text/html; charset=utf-8"
    assert int(headers["content-length"]) == len(body)
    for name, value in headers.items():  # a HEAD says what its GET says
        assert head_headers[name] == value, name


def test_ping_answers_ok(share):
    assert share.ask("GET", "api/ping")[0::2] == (200, b'{"ok":true}')


def test_the_list_is_newest_first_with_the_count_the_bytes_and_the_room(share):
    for second in range(5):
        add(share, f"20261214T0000{second:02d}", bytes(1000 + second))
    with (share.recordings / "index.tsv").open("a") as index:
        index.write("a\tline\twith\tsix\tfields\tinstead\n")

    status, _, body = share.ask("GET", "api/list")
    got = json.loads(body)

    assert status == 200
    assert (got["ok"], got["count"], got["total_bytes"]) == (True, 5, 5010)
    assert isinstance(got["free"], int) and got["free"] > 0
    assert [row["id"] for row in got["recordings"]] == [
        f"20261214T0000{second:02d}" for second in range(4, -1, -1)
    ]
    assert got["recordings"][0] == {
        "id": "20261214T000004",
        "file": "20261214T000004.mp3",
        "t": 1797257453,
        "dur": 0,
        "bytes": 1004,
    }


def test_the_list_of_nothing_is_empty(share):
    got = json.loads(share.ask("GET", "api/list")[2])

    assert got["ok"] is True
    assert (got["count"], got["total_bytes"], got["recordings"]) == (0, 0, [])


def test_a_file_is_sent_whole_with_the_headers_a_player_needs(share):
    data = bytes((i * 7 + 3) % 256 for i in range(300_000))
    add(share, "a", data)

    status, headers, body = share.ask("GET", "api/file/a")

    assert (status, body) == (200, data)
    assert headers["content-type"] == "audio/mpeg"
    assert headers["accept-ranges"] == "bytes"
    assert int(headers["content-length"]) == len(data)
    assert "content-range" not in headers
    assert "content-disposition" not in headers


def test_a_file_opens_only_by_the_name_in_its_line(share):
    named = bytes(range(200))
    add(share, "a1", named, name="under another name.mp3")
    (share.recordings / "unlisted.mp3").write_bytes(b"u" * 50)
    with (share.recordings / "index.tsv").open("a") as index:
        index.write("bad\t../page.html\t0\t0\t0\n")

    assert share.ask("GET", "api/file/a1")[2] == named
    for ident in ["unlisted", "a1.mp3", "..%2Funlisted.mp3", "bad", ""]:
        assert share.ask("GET", f"api/file/{ident}")[0::2] == (404, words(share).unknown_id), ident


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
def test_a_range_gets_exactly_those_bytes(share, header, status, piece, content_range):
    add(share, "a", DATA)

    got_status, headers, body = share.ask("GET", "api/file/a", headers={"Range": header})

    assert got_status == status, body
    assert headers.get("content-range") == content_range
    assert headers["accept-ranges"] == "bytes"
    if status == 206:
        assert (body, int(headers["content-length"])) == (piece, len(piece))
    elif status == 200:
        assert body == DATA


def test_an_empty_file_is_sent_whole_and_refuses_every_range(share):
    add(share, "empty", b"")

    status, headers, body = share.ask("GET", "api/file/empty")
    assert (status, body) == (200, b"")
    assert headers["content-length"] == "0"

    for header in ["bytes=0-", "bytes=-5", "bytes=0-0"]:
        status, headers, _ = share.ask("GET", "api/file/empty", headers={"Range": header})
        assert (status, headers.get("content-range")) == (416, "bytes */0"), header


@pytest.mark.parametrize(
    ("headers", "status", "length"),
    [({}, 200, N), ({"Range": "bytes=10-19"}, 206, 10)],
)
def test_head_of_a_file_answers_the_headers_of_its_get_and_no_body(share, headers, status, length):
    add(share, "a", DATA)

    got_status, got_headers, body = share.ask("HEAD", "api/file/a", headers=headers)

    assert (got_status, body) == (status, b"")
    assert int(got_headers["content-length"]) == length
    assert got_headers["content-type"] == "audio/mpeg"


def test_a_download_names_the_file_of_its_line(share):
    add(share, "a1", DATA, name="under another name.mp3")

    headers = share.ask("GET", "api/file/a1?dl=1")[1]

    assert headers["content-disposition"] == 'attachment; filename="under another name.mp3"'
    assert "content-disposition" not in share.ask("GET", "api/file/a1?dl=0")[1]


def test_voice_memos_download_from_the_same_page_as_recordings(share):
    memo_id = "memo-20261216T090000-1234abcde567f890"
    add(share, "a1", DATA)
    add(share, memo_id, DATA[:200])

    listing = json.loads(share.ask("GET", "api/list")[2])
    assert [row["id"] for row in listing["recordings"]] == [memo_id, "a1"]
    status, headers, body = share.ask("GET", f"api/file/{memo_id}?dl=1")
    assert (status, body) == (200, DATA[:200])
    assert headers["content-disposition"] == f'attachment; filename="{memo_id}.mp3"'


def test_delete_removes_the_file_and_the_line_and_leaves_the_rest(share):
    add(share, "a", DATA)
    add(share, "b", DATA[:100])
    add(share, "c", DATA[:50])

    status, _, body = share.ask("POST", "api/delete", body=b"id=b\n")

    assert (status, json.loads(body)) == (200, {"ok": True, "id": "b"})
    assert not (share.recordings / "b.mp3").exists()
    assert share.ask("GET", "api/file/b")[0] == 404
    listed = json.loads(share.ask("GET", "api/list")[2])["recordings"]
    assert [row["id"] for row in listed] == ["c", "a"]
    assert (share.recordings / "a.mp3").read_bytes() == DATA


@pytest.mark.parametrize("body", [b"id=no-such-recording", b"id=", b"other=a", b""])
def test_delete_refuses_an_id_that_does_not_exist(share, body):
    add(share, "a", DATA)

    status, _, got = share.ask("POST", "api/delete", body=body)

    assert status == 200
    assert json.loads(got) == {"ok": False, "error": "unknown_id"}
    assert (share.recordings / "a.mp3").read_bytes() == DATA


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
def test_another_method_on_a_known_path_is_405_with_allow(share, method, path, allow):
    status, headers, body = share.ask(method, path)

    assert status == 405
    assert headers["allow"] == allow
    if method != "HEAD":  # a HEAD never carries a body, whatever the server would say
        assert body == words(share).not_allowed


@pytest.mark.parametrize(
    "path",
    ["api/ping/", "api/nope", "api/file", "API/ping", "favicon.ico", "api/delete/x"],
)
def test_any_other_path_is_404_at_once(share, path):
    began = time.monotonic()

    status, _, body = share.ask("GET", path)

    assert (status, body) == (404, words(share).not_found)
    assert time.monotonic() - began < 0.9


def test_a_header_name_in_lower_case_is_read(share):
    add(share, "a", DATA)

    # Host: the bridge answers only its own address; the pen does not look.
    request = f"GET {share.base}api/file/a HTTP/1.1\r\n"
    got = raw(share, request.encode() + b"Host: 127.0.0.1\r\nrange: bytes=5-9\r\n\r\n")

    assert got is not None and got[0::2] == (206, DATA[5:10])


@pytest.mark.parametrize(
    ("method", "path"), [("GET", ""), ("GET", "api/ping"), ("GET", "api/nope")]
)
def test_every_answer_says_not_to_cache_and_to_close(share, method, path):
    headers = share.ask(method, path)[1]

    assert (headers.get("cache-control"), headers.get("connection")) == ("no-store", "close")
