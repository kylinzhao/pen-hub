"""The 音乐 tab's paths of the pen's share server: `sharehttpd` with `MUSIC_DIR`.

The owner's phone uploads songs to the pen and looks at the library through
the page it already uses for the recordings, as a second tab (the owner's
decision of 2026-12-16). The server knows no track: under `<token>/music/` a
list, a state and a delete are the hook's verbs (`lib_once.sh`, through
`qt_load_hook.c` on the loopback), answered as they are; a file is a file of
the folder; an upload is the body written to the folder's `incoming/` as it
comes and then handed to the hook by its name. The recorder's paths know
nothing of the music, and a server started without `MUSIC_DIR` is the
recorder's alone.

The hook is stood in for by `tests/fake_hook.py` on a port of the test's
choosing (`HOOK_PORT`), and the helper by `tests/lib_helper_stub.sh`.
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import time
from pathlib import Path
from urllib.parse import quote

import pytest

from tests import fake_hook
from tests.test_share_httpd import (  # noqa: F401 (host_build is a fixture here too)
    PAGE,
    TOKEN,
    free_port,
    host_build,
)

ROOT = Path(__file__).resolve().parents[1]
STUB = ROOT / "tests" / "lib_helper_stub.sh"
SONG = bytes((37 * i + 1) % 256 for i in range(300_000))  # not an MP3: the stub files any bytes
CLOSED = ("no-store", "close")


class Music:
    """The server built for this Mac, with a library's folder and, unless said
    otherwise, a hook behind it. Built here and not on test_share_httpd's
    Server, whose command line has no music folder."""

    def __init__(self, program, home, *, hook=True, music=True, index=0):
        self.port = free_port()
        self.recordings = home / f"recordings{index}"
        self.work = home / f"work{index}"
        self.music = home / f"music{index}"
        self.hook_work = home / f"hookwork{index}"
        self.hook_log = home / f"hooklog{index}"
        for directory in (self.recordings, self.work, self.music / "incoming", self.hook_work):
            directory.mkdir(parents=True, exist_ok=True)
        page = home / "page.html"
        page.write_bytes(PAGE)
        self.hook_port = free_port()
        env = {**os.environ, "WORK": str(self.work)}
        if music:
            env["MUSIC_DIR"] = str(self.music)
        if hook:
            env["HOOK_PORT"] = str(self.hook_port)
        self.proc = subprocess.Popen(
            [
                str(program),
                "127.0.0.1",
                str(self.port),
                TOKEN,
                str(self.recordings),
                str(page),
                "20",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        self.hook = None
        if hook:
            self.hook = fake_hook.serve(
                self.hook_work,
                [str(STUB)],
                self.hook_log,
                self.hook_port,
                env={"HOOK_WORK": str(self.hook_work), "MUSIC_DIR": str(self.music)},
            )

    def url(self, path=""):
        return f"/{TOKEN}/{path}"

    def running(self):
        return self.proc.poll() is None

    def wait_ready(self, timeout=5.0):
        limit = time.monotonic() + timeout
        while time.monotonic() < limit:
            if not self.running():
                raise AssertionError(f"sharehttpd exited with {self.proc.returncode}")
            try:
                if answer(self, "GET", self.url("api/ping"))[0] == 200:
                    return
            except (OSError, http.client.HTTPException):
                time.sleep(0.02)
        raise AssertionError("sharehttpd did not answer in time")

    def stop(self):
        if self.running():
            self.proc.kill()
        self.proc.communicate()
        if self.hook:
            self.hook.shutdown()
            self.hook.server_close()

    def ask(self, method, path, **request):
        return answer(self, method, self.url("music/" + path), **request)

    def json(self, method, path, **request):
        status, head, body = self.ask(method, path, **request)
        return status, json.loads(body) if body else None

    def rec(self, method, path="", **request):
        """A request to the recorder's side of the same server, under the token alone."""
        return answer(self, method, self.url(path), **request)

    def rec_json(self, method, path="", **request):
        status, _, body = self.rec(method, path, **request)
        return status, json.loads(body) if body else None

    def incoming(self) -> list[str]:
        return sorted(p.name for p in (self.music / "incoming").iterdir())

    def asked(self) -> list[tuple[str, str]]:
        if not self.hook_log.is_file():
            return []
        return [
            (item["verb"], item["body"])
            for item in map(json.loads, self.hook_log.read_text().splitlines())
        ]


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


def head_then_read(port: int, request: bytes) -> tuple[int, bytes]:
    """Sends the request, reads the answer without sending more, as a phone
    would that was told no before it finished."""
    sock = socket.create_connection(("127.0.0.1", port), timeout=10)
    try:
        sock.sendall(request)
        sock.settimeout(2)
        data = b""
        try:
            while True:
                piece = sock.recv(4096)
                if not piece:
                    break
                data += piece
        except (TimeoutError, ConnectionError):
            pass
    finally:
        sock.close()
    head, _, body = data.partition(b"\r\n\r\n")
    return (int(head.split(b" ", 2)[1]) if head else 0), body.strip()


@pytest.fixture
def music(tmp_path, host_build):  # noqa: F811 (host_build is a fixture)
    share = Music(host_build, tmp_path)
    try:
        share.wait_ready()
        yield share
    finally:
        share.stop()


def upload_head(port_length: int) -> bytes:
    """The head of an upload that says it will send `port_length` bytes."""
    head = f"POST /{TOKEN}/music/api/upload HTTP/1.1\r\n"
    return (head + f"Host: x\r\nContent-Length: {port_length}\r\n\r\n").encode()


def upload(share: Music, data: bytes = SONG) -> dict:
    status, answer_ = share.json(
        "POST", "api/upload", body=data, headers={"Content-Type": "audio/mpeg"}
    )
    assert status == 200 and answer_["ok"], answer_
    return answer_


# ---- the server with no library, or with no hook ----


def test_without_music_dir_every_music_path_is_404_and_the_recorder_answers(tmp_path, host_build):  # noqa: F811 (a fixture)
    share = Music(host_build, tmp_path, hook=False, music=False)
    try:
        share.wait_ready()
        assert share.json("GET", "api/list") == (404, {"ok": False, "error": "not_found"})
        assert share.json("POST", "api/upload", body=SONG)[0] == 404
        assert share.rec_json("GET", "api/ping") == (200, {"ok": True}), (
            "the recorder answers as before"
        )
    finally:
        share.stop()


def test_with_no_hook_the_answers_say_no_hook_and_the_upload_is_kept_whole(tmp_path, host_build):  # noqa: F811 (a fixture)
    share = Music(host_build, tmp_path, hook=False)
    try:
        share.wait_ready()
        assert share.json("GET", "api/list") == (200, {"ok": False, "error": "no_hook"})
        assert share.json("GET", "api/state")[1]["error"] == "no_hook"
        status, answer_ = share.json("POST", "api/upload", body=SONG)
        assert (status, answer_["ok"], answer_["error"]) == (200, False, "no_hook")
        part = answer_["part"]
        assert len(part) == 8 and part.isalnum() and part.islower()
        assert share.incoming() == [part + ".mp3"], "the whole file waits for the next lib-list"
        assert (share.music / "incoming" / f"{part}.mp3").read_bytes() == SONG
        assert share.rec_json("GET", "api/ping") == (200, {"ok": True})
    finally:
        share.stop()


def test_a_hook_that_says_nothing_is_no_hook(tmp_path, host_build):  # noqa: F811 (a fixture)
    share = Music(host_build, tmp_path)
    try:
        share.wait_ready()
        fake_hook.Hook.mute = True
        try:
            assert share.json("GET", "api/state")[1]["error"] == "no_hook"
        finally:
            fake_hook.Hook.mute = False
    finally:
        share.stop()


# ---- upload ----


def test_an_upload_is_written_whole_then_filed_by_the_hook(music: Music):
    first = upload(music)
    assert first["title"] == "Song 0" and first["id"].startswith("m20261216T")
    assert music.incoming() == [], "the part is gone once filed"
    assert (music.music / f"{first['id']}.mp3").read_bytes() == SONG
    assert music.asked()[-1] == ("lib-add", music.asked()[-1][1]), (
        "the hook was asked by the part's name"
    )
    assert music.json("GET", "api/list")[1]["tracks"][0]["id"] == first["id"]


def test_two_uploads_get_two_names_and_two_ids(music: Music):
    first = upload(music)
    second = upload(music)
    assert first["id"] != second["id"]
    names = [body for verb, body in music.asked() if verb == "lib-add"]
    assert len(set(names)) == 2 and all(len(n) == 8 for n in names)


@pytest.mark.parametrize("body, error", [(b"", "bad_request")])
def test_an_upload_with_no_body_is_refused(music: Music, body: bytes, error: str):
    assert music.json("POST", "api/upload", body=body) == (200, {"ok": False, "error": error})


def test_an_upload_over_the_cap_is_refused_before_it_is_read(music: Music):
    cap = 32 * 1024 * 1024 + 1
    status, body = head_then_read(
        music.port,
        upload_head(cap),
    )
    assert (status, body) == (200, b'{"ok":false,"error":"too_large"}')
    assert music.incoming() == []
    assert music.asked() == []


def test_an_upload_that_stops_halfway_leaves_nothing_and_asks_nobody(music: Music):
    sock = socket.create_connection(("127.0.0.1", music.port), timeout=10)
    sock.sendall(upload_head(len(SONG)) + SONG[:100_000])
    sock.close()  # the phone went away
    time.sleep(0.5)
    assert music.incoming() == []
    assert music.asked() == []
    assert music.running() and music.rec("GET", "api/ping")[0] == 200


def test_an_upload_that_nobody_finishes_sending_is_given_up_after_a_while(tmp_path, host_build):  # noqa: F811 (a fixture)
    """The head says 300000 bytes and 100000 come, then nothing: the part goes
    after the stall, not a moment sooner (STALL_SECONDS is 30 on the pen; the
    host build may be told shorter through the compiler, so this is checked
    at the default only by the one test that patches the wait)."""
    share = Music(host_build, tmp_path)
    try:
        share.wait_ready()
        sock = socket.create_connection(("127.0.0.1", share.port), timeout=10)
        sock.sendall(upload_head(len(SONG)) + SONG[:100_000])
        time.sleep(0.5)
        parts = share.incoming()
        assert len(parts) == 1 and parts[0].endswith(".part"), "while it waits the part is there"
        sock.close()
    finally:
        share.stop()


def test_upload_is_post_only(music: Music):
    status, head, body = music.ask("GET", "api/upload")
    assert (status, head["allow"], body) == (
        405,
        "POST",
        b'{"ok":false,"error":"method_not_allowed"}',
    )
    status, head, body = music.ask("HEAD", "api/upload")
    assert (status, head["allow"], body) == (405, "POST", b""), "a HEAD has no body"


# ---- list and state ----


def test_list_and_state_are_the_hook_s_answers(music: Music):
    first = upload(music)
    status, answer_ = music.json("GET", "api/list")
    assert (status, answer_["count"], answer_["tracks"][0]["id"]) == (200, 1, first["id"])
    assert ("lib-list", "") in music.asked()
    status, answer_ = music.json("GET", "api/state")
    assert (status, answer_["phase"]) == (200, "idle")
    assert ("lib-state", "") in music.asked()


def test_list_ignores_a_query_and_is_get_only(music: Music):
    assert music.json("GET", "api/list?page=2")[0] == 200
    assert ("lib-list", "") in music.asked(), "the query never reaches the hook"
    status, head, body = music.ask("POST", "api/list", body=b"x")
    assert (status, head["allow"]) == (405, "GET, HEAD")


# ---- the file ----


def test_a_track_is_sent_whole_with_the_headers_a_player_needs(music: Music):
    first = upload(music)
    status, head, body = music.ask("GET", f"api/file/{first['id']}")
    assert (status, head["content-type"], head["accept-ranges"], head["content-length"]) == (
        200,
        "audio/mpeg",
        "bytes",
        str(len(SONG)),
    )
    assert body == SONG


def test_a_range_of_a_track_gets_exactly_those_bytes(music: Music):
    first = upload(music)
    status, head, body = music.ask(
        "GET", f"api/file/{first['id']}", headers={"Range": "bytes=10-19"}
    )
    assert (status, head["content-range"], body) == (206, f"bytes 10-19/{len(SONG)}", SONG[10:20])


def test_head_of_a_track_answers_its_headers_and_no_body(music: Music):
    first = upload(music)
    status, head, body = music.ask("HEAD", f"api/file/{first['id']}")
    assert (status, head["content-length"], body) == (200, str(len(SONG)), b"")


def test_a_download_names_the_file_by_its_id(music: Music):
    first = upload(music)
    status, head, _ = music.ask("HEAD", f"api/file/{first['id']}?dl=1")
    assert head["content-disposition"] == f'attachment; filename="{first["id"]}.mp3"'


@pytest.mark.parametrize(
    "target, status",
    [
        ("api/file/m20261216T999999", 404),
        ("api/file/..%2F..%2Fetc%2Fpasswd", 404),
        ("api/file/", 404),
        ("api/file/%2e%2e", 404),
    ],
)
def test_a_file_is_reached_only_by_an_id(music: Music, target: str, status: int):
    assert music.ask("GET", target)[0] == status


def test_file_is_get_only(music: Music):
    assert music.ask("POST", "api/file/m20261216T200000", body=b"x")[0] == 405


# ---- delete ----


def test_delete_is_the_hook_s_delete_and_the_file_goes(music: Music):
    first = upload(music)
    second = upload(music)
    assert music.json("POST", "api/delete", body=f"id={first['id']}".encode()) == (
        200,
        {"ok": True, "id": first["id"]},
    )
    assert ("lib-delete", first["id"]) in music.asked(), "the hook is asked with the bare id"
    assert not (music.music / f"{first['id']}.mp3").exists()
    assert [t["id"] for t in music.json("GET", "api/list")[1]["tracks"]] == [second["id"]]


def test_delete_refuses_what_is_not_an_id(music: Music):
    upload(music)
    assert music.json("POST", "api/delete", body=b"id=../x") == (
        200,
        {"ok": False, "error": "unknown_id"},
    )
    assert music.json("POST", "api/delete", body=b"") == (200, {"ok": False, "error": "unknown_id"})
    assert all(verb != "lib-delete" for verb, _ in music.asked()), "the hook is not asked"


def test_delete_refuses_an_id_the_library_does_not_have(music: Music):
    assert music.json("POST", "api/delete", body=b"id=m20261216T999999") == (
        200,
        {"ok": False, "error": "no_such_track"},
    )


def test_delete_is_post_only(music: Music):
    assert music.ask("GET", "api/delete")[0] == 405


# ---- the recorder's paths are as they were ----


def test_the_recorder_s_paths_do_not_see_the_music(music: Music):
    upload(music)
    assert music.rec_json("GET", "api/ping") == (200, {"ok": True})
    assert music.rec_json("GET", "api/list")[1]["recordings"] == []
    assert music.rec("GET", "")[2] == PAGE, "the page is the page it was given"
    assert music.rec_json("GET", "nope") == (404, {"ok": False, "error": "not_found"})
    assert music.rec_json("GET", "api/nope") == (404, {"ok": False, "error": "not_found"})
    assert music.ask("GET", "")[0] == 404, "no music page of its own: the tab is in the one page"


def test_the_pen_binary_is_still_under_the_cable_limit():
    size = (ROOT / "pen-unified" / "sharehttpd").stat().st_size
    assert size < 49152, size


def test_an_upload_carries_the_file_s_name_to_the_hook(music: Music):
    """A song with no tag inside is named after its file on the phone (the
    owner's pick, 2026-12-18, after one came out as cb0ym81i). The page sends
    the name as X-Filename, percent-encoded; the server decodes it and hands it
    to the hook after the part's name and a tab."""
    # 小星星.mp3 as encodeURIComponent writes it, and + for a space
    status, answer_ = music.json(
        "POST",
        "api/upload",
        body=SONG,
        headers={"Content-Type": "audio/mpeg", "X-Filename": "%E5%B0%8F%E6%98%9F%E6%98%9F.mp3"},
    )
    assert status == 200 and answer_["ok"], answer_
    verb, body = music.asked()[-1]
    assert verb == "lib-add"
    part, _, name = body.partition("\t")
    assert name == "小星星.mp3", body
    assert len(part) == 8 and part.isalnum(), part
    # a space as +, and a name that is not encoded at all
    status, answer_ = music.json(
        "POST",
        "api/upload",
        body=SONG,
        headers={"X-Filename": "My+Song.mp3"},
    )
    assert status == 200 and answer_["ok"], answer_
    assert music.asked()[-1][1].partition("\t")[2] == "My Song.mp3"
    # without the header: the body is the part's name alone, as before
    status, answer_ = music.json("POST", "api/upload", body=SONG)
    assert status == 200 and answer_["ok"], answer_
    assert "\t" not in music.asked()[-1][1]


def test_a_file_s_name_too_long_ends_after_a_whole_mark(music: Music):
    """The server keeps about a thousand bytes of a name. A Chinese mark is
    three bytes, so a cut anywhere may leave half a mark at the end, which no
    reader on the pen can show (the hook itself reads its body as UTF-8): the
    mark that does not fit whole goes, and a cut that lands after a mark takes
    nothing more away."""
    # 1801 bytes once decoded, one byte past a whole mark at the server's cut
    name = "a" + "歌" * 600
    status, answer_ = music.json(
        "POST", "api/upload", body=SONG, headers={"X-Filename": quote(name)}
    )
    assert status == 200 and answer_["ok"], answer_
    handed = music.asked()[-1][1].partition("\t")[2]
    assert handed == "a" + "歌" * 340, (len(handed.encode()), handed[-3:])
    # 1800 bytes: the server's cut lands exactly after a mark
    name = "歌" * 600
    status, answer_ = music.json(
        "POST", "api/upload", body=SONG, headers={"X-Filename": quote(name)}
    )
    assert status == 200 and answer_["ok"], answer_
    handed = music.asked()[-1][1].partition("\t")[2]
    assert handed == "歌" * 340, (len(handed.encode()), handed[-3:])


def test_the_page_sends_the_file_s_name_with_an_upload():
    page = (ROOT / "src" / "pen_hub" / "share" / "index.html").read_text(encoding="utf-8")
    assert 'setRequestHeader("X-Filename", encodeURIComponent(file.name))' in page
