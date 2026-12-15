"""The radio of the music room: 城市之声 · 城市电台 on the pen.

The pen is not here, so nothing of the radio runs where it will run. What
these checks hold instead, on this Mac:

- the feeder (`radio_hls.sh`) against the real network, one station of each
  family, and against a small HLS origin in this file for the corner cases of
  `docs/research/plays/radio.md` §3.6, where it must give the same bytes as
  `scripts/radio_feeder_sim.py`, the Python stand-in the research validated;
- the verbs (`radio_once.sh`) with the chain really running: the real feeder
  and the real watcher, the engine built for this Mac by `tests/conftest.py`,
  and a stub in place of `gst-launch-1.0` that reads at the pace of a player
  and plays through a stub `aplay`. `RADIO_SH` names the shell they run under
  (`/bin/sh` here; `dash` is the closest relative of the pen's busybox ash
  that this Mac has);
- the two pages, as text: JavaScript 5, the skeleton of a page of the stock
  stack, the verbs they call, the words the design shows.
"""

from __future__ import annotations

import http.server
import json
import math
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
DIRECTORY = UNIFIED / "radio-stations.json"
FEEDER = UNIFIED / "radio_hls.sh"
ENTRY = UNIFIED / "radio_once.sh"
SCRIPTS = sorted(UNIFIED.glob("radio_*.sh"))
PAGES = ["RadioPage.qml", "RadioCityPage.qml"]
SIM = ROOT / "scripts" / "radio_feeder_sim.py"
SH = os.environ.get("RADIO_SH", "/bin/sh")
USB_LIMIT = 49152  # each file: the cable cannot carry more in one piece
BYTES_A_SECOND = 32000  # S16 LE mono at 16 kHz: two bytes a sample
PROXIES = ("http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")
# The same expression as tests/test_unified.py: anything newer than JavaScript 5.
ES6 = re.compile(r"\b(?:let|const)\s+\w|\)\s*=>|\b=>\s*\{|`[^`]*`")

STUB_PLAYER = """import os
import select
import signal
import subprocess
import sys
import time

# Stands in for gst-launch-1.0: reads the stream on stdin as a player pulls
# it, plays it through $APLAY and writes the same S16 LE mono to stdout for
# the scope. $GST_LOG gets a line whenever it was frozen (SIGSTOP) and, in
# $GST_LOG.count, how many bytes came in and went on out.
CHUNK = 3200  # 100 ms of sound
LEAD = int(os.environ.get("GST_LEAD", str(24 * CHUNK)))
log = os.environ["GST_LOG"]
out = sys.stdout.buffer
sink = None
if os.environ.get("APLAY"):
    sink = subprocess.Popen(
        [os.environ["APLAY"], "-q", "-D", "default", "-f", "S16_LE",
         "-r", "16000", "-c", "1", "-t", "raw"],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
# The sink goes when the player goes, as alsasink does inside gst-launch.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
held = bytearray()
eof = False
given = written = 0
due = time.monotonic()
while True:
    while not eof and len(held) < LEAD:
        if not select.select([0], [], [], 0)[0]:
            break
        data = os.read(0, 65536)
        if not data:
            eof = True
            break
        held += data
        given += len(data)
    if len(held) >= CHUNK:
        piece = bytes(held[:CHUNK])
        del held[:CHUNK]
        out.write(piece)
        out.flush()
        written += CHUNK
        if sink:
            sink.stdin.write(piece)
            sink.stdin.flush()
        with open(log + ".count.tmp", "w") as fh:
            fh.write("%d %d\\n" % (given, written))
        os.replace(log + ".count.tmp", log + ".count")
    elif eof:
        break
    else:  # the stream has nothing yet: wait for it
        select.select([0], [], [], 0.1)
        due = time.monotonic()
        continue
    due += 0.1
    wait = due - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    elif wait < -0.5:  # the night went by: somebody stopped us
        with open(log, "a") as fh:
            fh.write("frozen %.1f\\n" % -wait)
        due = time.monotonic()
"""

STUB_APLAY = """import os
import sys
import time

# Stands in for aplay: consumes what it is given at the pace of sound and
# keeps in $APLAY_LOG how many bytes it has played.
played = 0
due = time.monotonic()
while True:
    data = sys.stdin.buffer.read(3200)
    if not data:
        break
    played += len(data)
    due += 0.1
    if due > time.monotonic():
        time.sleep(due - time.monotonic())
    with open(os.environ["APLAY_LOG"] + ".tmp", "w") as fh:
        fh.write("%d\\n" % played)
    os.replace(os.environ["APLAY_LOG"] + ".tmp", os.environ["APLAY_LOG"])
"""


def tone(n: int) -> bytes:
    """One second of S16 LE mono at 16 kHz: a sine, a little different by segment."""
    rate = 330 + 110 * (n % 4)
    return b"".join(
        struct.pack("<h", round(6000 * math.sin(2 * math.pi * rate * i / 16000)))
        for i in range(BYTES_A_SECOND // 2)
    )


class OriginHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_args) -> None:
        pass

    def do_GET(self) -> None:
        url = urllib.parse.urlsplit(self.path)
        self.server.hits.append(url.path)
        if url.path == "/live/index.m3u8":
            body, kind = self.server.playlist().encode(), "application/vnd.apple.mpegurl"
        elif url.path.startswith("/live/seg-"):
            body, kind = tone(int(url.path[10:-4])), "audio/aac"
        else:
            file = self.server.root / url.path.lstrip("/")
            if not file.is_file():
                self.send_response(404)  # no body: a failed segment is nothing, not a page
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body = file.read_bytes()
            kind = "application/vnd.apple.mpegurl" if file.suffix == ".m3u8" else "audio/aac"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Origin(http.server.ThreadingHTTPServer):
    """A small HLS origin on the loopback: the files of a directory, and one
    live playlist under /live/ that gains a segment of one second each second.
    """

    daemon_threads = True

    def __init__(self, root: Path):
        self.root, self.hits = root, []
        self.t0 = time.monotonic() - 12  # its window is full from the first playlist on
        super().__init__(("127.0.0.1", 0), OriginHandler)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    def playlist(self) -> str:
        newest = int(time.monotonic() - self.t0) - 1
        oldest = max(0, newest - 5)
        lines = [
            "#EXTM3U",
            "#EXT-X-VERSION:3",
            f"#EXT-X-MEDIA-SEQUENCE:{oldest}",
            "#EXT-X-TARGETDURATION:1",
        ]
        for n in range(oldest, newest + 1):
            lines += ["#EXTINF:1.0,", f"seg-{n}.aac"]
        return "\n".join(lines) + "\n"


@pytest.fixture
def origin(tmp_path: Path):
    """The origin, its static files in tmp_path/web, on a port of its own."""
    (tmp_path / "web").mkdir()
    server = Origin(tmp_path / "web")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def no_proxy(monkeypatch) -> None:
    """The pen has no proxy: the feeds are reached the way it reaches them."""
    for name in PROXIES:
        monkeypatch.delenv(name, raising=False)


def clean_env(**more) -> dict:
    return dict({k: v for k, v in os.environ.items() if k not in PROXIES}, **more)


def read(name: str) -> str:
    return (UNIFIED / name).read_text(encoding="utf-8")


# ---- the feeder ----


def run_feeder(url: str, work: Path, seconds: float | None = None, **options) -> tuple:
    """(exit code, the bytes, the stderr) of radio_hls.sh on url, its files in work.

    The stream goes to a file next to work: a pipe would hold 64 KB and lose
    the rest. With seconds the feeder stops by itself between two segments
    once that long has passed.
    """
    stream = work.with_suffix(".stream")
    with stream.open("wb") as out:
        done = subprocess.run(
            [SH, str(FEEDER), url],
            env=clean_env(WORK=str(work), RADIO_SECONDS=str(seconds or 0), **options),
            stdout=out,
            stderr=subprocess.PIPE,
            timeout=60,
        )
    return done.returncode, stream.read_bytes(), done.stderr


def write_fixtures(root: Path, origin: Origin) -> dict:
    """The corner cases of the design's §3.6: a playlist each, and the bytes the feeder gives.

    The segments claim 0.2 s: the stand-in sleeps after each one it fetched.
    """
    for i in range(1, 5):
        (root / f"seg{i}.aac").write_bytes(f"SEG{i}".encode())
    (root / "init.mp4").write_bytes(b"INIT")
    base = origin.url
    head = "#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-MEDIA-SEQUENCE:{seq}\n#EXT-X-TARGETDURATION:2\n"
    cases = {}
    for name, text, want in [
        (
            "crlf",  # CR before every line end, a title after the EXTINF comma
            "#EXTM3U\r\n#EXT-X-VERSION:3\r\n#EXT-X-MEDIA-SEQUENCE:7\r\n"
            "#EXT-X-TARGETDURATION:2\r\n#EXTINF:0.2, first one\r\n../seg1.aac\r\n"
            "#EXTINF:0.2, no desc\r\n../seg2.aac\r\n#EXTINF:0.2,\r\n../seg3.aac\r\n",
            b"SEG1SEG2SEG3",
        ),
        (
            # relative, from the root, protocol-relative, absolute, and one that is not there
            "addresses",
            head.format(seq=0) + "#EXTINF:0.2,\n../seg1.aac\n#EXTINF:0.2,\n/seg2.aac\n"
            f"#EXTINF:0.2,\n{base.replace('http:', '')}/seg3.aac\n"
            f"#EXTINF:0.2,\n{base}/seg4.aac\n#EXTINF:0.2,\nmissing.aac\n",
            b"SEG1SEG2SEG3SEG4",
        ),
        (
            "tokens",  # an init segment first, tokens kept, one directory up
            head.format(seq=3) + '#EXT-X-MAP:URI="../init.mp4"\n'
            "#EXTINF:0.2,\n../seg1.aac?token=a1\n#EXTINF:0.2,\n"
            "../seg2.aac?token=a2\n#EXTINF:0.2,\n../seg3.aac\n",
            b"INITSEG1SEG2SEG3",
        ),
    ]:
        (root / name).mkdir()
        (root / name / "index.m3u8").write_text(text)
        cases[name] = (f"{base}/{name}/index.m3u8?token=playlist", want)
    (root / "master" / "media").mkdir(parents=True)
    (root / "master" / "index.m3u8").write_text(  # a master whose variant address is relative
        '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=64000,CODECS="mp4a.40.2"\nmedia/index.m3u8\n'
    )
    (root / "master" / "media" / "index.m3u8").write_text(
        head.format(seq=9) + "#EXTINF:0.2,\n../../seg1.aac\n#EXTINF:0.2,\n../../seg2.aac\n"
    )
    cases["master"] = (f"{base}/master/index.m3u8", b"SEG1SEG2")
    (root / "gap").mkdir()
    (root / "gap" / "index.m3u8").write_text("<html>not a playlist</html>")
    cases["not-a-playlist"] = (f"{base}/gap/index.m3u8", b"")
    return cases


FAMILIES = [
    "nat-01",
    "bj-01",
    "sh-04",
]  # one of each: CNR's TS, Beijing's short TS, qingting's ADTS


def station(station_id: str) -> dict:
    return next(
        s
        for city in json.loads(DIRECTORY.read_text(encoding="utf-8"))["cities"]
        for s in city["stations"]
        if s["id"] == station_id
    )


@pytest.mark.parametrize("station_id", FAMILIES)
def test_the_feeder_feeds_one_station_of_each_family_to_ffprobe(no_proxy, tmp_path, station_id):
    known = station(station_id)
    reach = subprocess.run(
        ["curl", "-4", "--noproxy", "*", "-sS", "-f", "-m", "6", "-o", os.devnull, known["url"]],
        capture_output=True,
        text=True,
    )
    if reach.returncode != 0:
        pytest.skip(f"the network does not reach {known['url']}: {reach.stderr.strip()}")
    code, stream, err = run_feeder(known["url"], tmp_path / "work", seconds=15)
    assert (code, err) == (0, b""), err
    stream_file = tmp_path / "work.stream"
    shown = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_name,sample_rate,channels",
            "-of",
            "json",
            str(stream_file),
        ],
        capture_output=True,
        text=True,
    )
    rate = "48000" if known["seg"] == "ts-aac" else "44100"
    assert json.loads(shown.stdout)["streams"] == [
        {"codec_name": "aac", "sample_rate": rate, "channels": 2}
    ]
    decoded = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-i",
            str(stream_file),
            "-f",
            "s16le",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-",
        ],
        capture_output=True,
    )
    assert decoded.stderr == b"", decoded.stderr
    assert len(decoded.stdout) >= 10 * BYTES_A_SECOND, f"{len(stream)} bytes in 15 s"


@pytest.mark.parametrize("name", ["crlf", "addresses", "tokens", "master"])
def test_the_feeder_gives_the_same_bytes_as_the_python_stand_in(no_proxy, tmp_path, origin, name):
    url, want = write_fixtures(tmp_path / "web", origin)[name]
    code, stream, err = run_feeder(
        url, tmp_path / "work", POLL="1", IDLE_ROUNDS="2", RADIO_LEAD="0"
    )
    assert (code, err) == (3, b""), (
        code,
        err,
    )  # a playlist that stops moving: exit 3, nothing said
    assert stream == want
    stand_in = subprocess.run(
        [sys.executable, str(SIM), url, "2"],
        env=clean_env(),
        capture_output=True,
        timeout=30,
    )
    # The stand-in knows no #EXT-X-MAP: the feeder has that one segment more.
    assert stream in (stand_in.stdout, b"INIT" + stand_in.stdout)


def test_the_feeder_passes_over_a_missing_segment_and_gives_up_on_a_dead_address(
    no_proxy, tmp_path, origin
):
    cases = write_fixtures(tmp_path / "web", origin)
    code, stream, err = run_feeder(cases["addresses"][0], tmp_path / "a", POLL="1", IDLE_ROUNDS="3")
    assert (code, stream, err) == (3, b"SEG1SEG2SEG3SEG4", b"")
    assert origin.hits.count("/addresses/missing.aac") == 1, "asked once, then passed over"
    code, stream, err = run_feeder(cases["not-a-playlist"][0], tmp_path / "b", POLL="1")
    assert (code, stream, err) == (4, b"", b"")


def test_the_feeder_starts_near_the_live_edge_and_follows_the_window(no_proxy, tmp_path, origin):
    began = time.monotonic()
    live = int(began - origin.t0)
    _, stream, err = run_feeder(
        origin.url + "/live/index.m3u8", tmp_path / "work", seconds=3, RADIO_LEAD="4"
    )
    assert err == b""
    segments = [int(p[10:-4]) for p in origin.hits if p.startswith("/live/seg-")]
    # four seconds behind the newest segment at the first playlist, then one more a second
    assert 0 <= live - segments[0] <= 6, segments[:3]
    assert segments == list(range(segments[0], segments[0] + len(segments)))
    assert len(stream) == len(segments) * BYTES_A_SECOND
    assert stream[:BYTES_A_SECOND] == tone(segments[0])


# ---- the directory ----


def test_the_directory_holds_25_hls_stations_with_ids_a_command_line_can_carry():
    cities = json.loads(DIRECTORY.read_text(encoding="utf-8"))["cities"]
    assert [(c["id"], c["name"], c["py"], c["dial"]) for c in cities] == [
        ("nat", "全国", "QG", "NATIONAL"),
        ("bj", "北京", "BJ", "BEIJING"),
        ("sh", "上海", "SH", "SHANGHAI"),
        ("gz", "广州", "GZ", "GUANGZHOU"),
        ("sz", "深圳", "SZ", "SHENZHEN"),
    ]
    ids = [s["id"] for c in cities for s in c["stations"]]
    assert len(ids) == 25 and len(set(ids)) == 25
    assert all(re.fullmatch(r"[a-z0-9-]+", i) for i in ids + [c["id"] for c in cities])
    for city in cities:
        for s in city["stations"]:
            assert s["kind"] == "hls" and s["url"].startswith("https://")
            assert s["url"].endswith(".m3u8") and s["seg"] in ("ts-aac", "aac")
            assert s["dur"] >= 1 and s["kbps"] > 0 and s["name"] and s["tag"]
            assert re.fullmatch(r"[A-Z0-9]+", s["py"])


def test_the_three_queries_of_the_design_answer_on_this_mac():
    """The three reads of §3.9, word for word, through the sqlite3 the helpers use."""
    file = str(DIRECTORY).replace("'", "''")

    def ask(what: str, rest: str = "") -> str:
        done = subprocess.run(
            [
                "sqlite3",
                ":memory:",
                f"select {what} from json_each(readfile('{file}'), '$.cities') c{rest};",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout.strip()

    cities = ask(
        "json_group_array(json_object('id', c.value->>'id', 'name', c.value->>'name',"
        " 'py', c.value->>'py', 'dial', c.value->>'dial'))"
    )
    assert json.loads(cities) == [
        {"id": "nat", "name": "全国", "py": "QG", "dial": "NATIONAL"},
        {"id": "bj", "name": "北京", "py": "BJ", "dial": "BEIJING"},
        {"id": "sh", "name": "上海", "py": "SH", "dial": "SHANGHAI"},
        {"id": "gz", "name": "广州", "py": "GZ", "dial": "GUANGZHOU"},
        {"id": "sz", "name": "深圳", "py": "SZ", "dial": "SHENZHEN"},
    ]
    stations = ask(
        "json_group_array(json_object('id', s.value->>'id', 'name', s.value->>'name',"
        " 'tag', s.value->>'tag'))",
        ", json_each(c.value, '$.stations') s where c.value->>'id'='bj'",
    )
    assert [s["id"] for s in json.loads(stations)] == ["bj-01", "bj-02", "bj-03", "bj-04", "bj-05"]
    assert (
        ask(
            "s.value->>'url', s.value->>'kind', s.value->>'seg', s.value->>'dur', c.value->>'dial'",
            ", json_each(c.value, '$.stations') s where s.value->>'id'='sh-01'",
        )
        == "https://ls.qingting.fm/live/270.m3u8|hls|aac|7|SHANGHAI"
    )


# ---- the verbs, with the chain running ----


class Radio:
    """The helpers run as the hook runs them: a verb, its body in <verb>.in, one JSON line out."""

    def __init__(self, home: Path, origin: Origin, pentools: str):
        self.home, self.origin = home, origin
        self.work, self.data, self.bin = home / "work", home / "data", home / "bin"
        for folder in (self.work, self.data, self.bin):
            folder.mkdir(parents=True)
        for name, text in (("player", STUB_PLAYER), ("aplay", STUB_APLAY)):
            (self.bin / f"stub_{name}.py").write_text(f"#!{sys.executable}\n{text}")
            (self.bin / f"stub_{name}.py").chmod(0o755)
        self.player_log, self.aplay_log = home / "player.log", home / "aplay.log"
        self.env = clean_env(
            WORK=str(self.work),
            RADIO_DATA=str(self.data),
            PENT=pentools,
            GST=str(self.bin / "stub_player.py"),
            APLAY=str(self.bin / "stub_aplay.py"),
            GST_LOG=str(self.player_log),
            APLAY_LOG=str(self.aplay_log),
            POLL="1",
        )
        # the directory with every station on the origin
        directory = json.loads(DIRECTORY.read_text(encoding="utf-8"))
        for city in directory["cities"]:
            for s in city["stations"]:
                s["url"] = origin.url + "/live/index.m3u8"
        (self.data / "radio-stations.json").write_text(json.dumps(directory, ensure_ascii=False))

    def run(self, verb: str, body: str | None = None, *args: str, timeout: float = 30) -> dict:
        if body is not None:
            (self.work / f"{verb}.in").write_text(body)
        done = subprocess.run(
            [SH, str(ENTRY), verb, *args],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        assert done.returncode == 0, done.stderr
        # what the hook passes on: starts with a brace, at most 8 KB, one line
        assert done.stdout.startswith("{") and done.stdout.endswith("\n"), done.stdout
        assert len(done.stdout.encode()) <= 8192 and done.stdout.count("\n") == 1, done.stdout
        return json.loads(done.stdout)

    def state_file(self) -> Path:
        return self.work / "radio-state.json"

    def state(self) -> dict:
        return json.loads(self.state_file().read_text())

    def wait_for(self, holds, timeout: float = 15) -> dict:
        """The first state file that holds, or an AssertionError once timeout passed."""
        until = time.monotonic() + timeout
        seen = None
        while time.monotonic() < until:
            try:
                seen = self.state()
            except (OSError, ValueError):
                seen = None
            if seen is not None and holds(seen):
                return seen
            time.sleep(0.1)
        raise AssertionError(
            f"no state in {timeout} s holds; the file says {seen}; {self.snapshot()}"
        )

    def snapshot(self) -> str:
        """What the radio looks like right now, for a failure to show."""

        def live(role: str) -> str:
            pid = self.pid(role)
            if pid is None:
                return f"{role}=-"
            stat = self.stat(pid)
            return f"{role}={pid}{stat[:1]}"

        frame = self.work / "radio-vis.json"
        age = f"{time.time() - frame.stat().st_mtime:.1f}s" if frame.exists() else "none"
        count = Path(f"{self.player_log}.count")
        played = count.read_text().strip().replace("\n", "/") if count.exists() else "none"
        log = (self.work / "radio.log").read_text(errors="replace")[-300:]
        return " ".join(
            [live(role) for role in ("watch", "feeder", "gst", "scope", "curl")]
            + [f"frame-age={age}", f"player={played}", f"log={log!r}"]
        )

    def playing(self, timeout: float = 15) -> dict:
        return self.wait_for(lambda s: s["phase"] == "playing", timeout)

    def pid(self, role: str) -> int | None:
        try:
            return int((self.work / f"radio-{role}.pid").read_text())
        except (OSError, ValueError):
            return None

    def other_pid(self, role: str, old: int, timeout: float) -> int:
        """The pid of role once it is another process than old."""
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            new = self.pid(role)
            if new is not None and new != old:
                return new
            time.sleep(0.05)
        raise AssertionError(f"{role} is still {old} after {timeout} s")

    @staticmethod
    def stat(pid: int) -> str:
        return subprocess.run(
            ["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True
        ).stdout.strip()

    @classmethod
    def stopped(cls, pid: int) -> bool:
        return cls.stat(pid).startswith("T")

    @classmethod
    def gone(cls, pid: int) -> bool:
        return cls.stat(pid) == ""

    def played(self) -> int:
        try:
            return int(self.aplay_log.read_text())
        except (OSError, ValueError):
            return 0

    def leftovers(self) -> list[str]:
        """The ps lines that still name the feeder, the player, its sink or the scope."""
        lines = subprocess.run(["ps", "-ef"], capture_output=True, text=True).stdout.splitlines()
        marks = (
            str(self.bin / "stub_player.py"),
            str(self.bin / "stub_aplay.py"),
            f"radio_hls.sh {self.origin.url}",
            f"{self.work}/radio-vis.json",
            f"radio_watch.sh {self.work}",
        )
        return [line for line in lines if any(mark in line for mark in marks)]


@pytest.fixture
def radio(tmp_path: Path, origin: Origin, pentools_host: str) -> Radio:
    rig = Radio(tmp_path, origin, pentools_host)
    try:
        yield rig
    finally:
        rig.run("radio-stop")  # and nothing of it is left for the next test


def test_radio_cities_and_radio_list_read_the_directory(radio: Radio):
    answer = radio.run("radio-cities")
    assert [c["id"] for c in answer["cities"]] == ["nat", "bj", "sh", "gz", "sz"]
    assert answer["cities"][1] == {"id": "bj", "name": "北京", "py": "BJ", "dial": "BEIJING"}
    answer = radio.run("radio-list", "sh")
    assert answer["city"] == "sh" and answer["name"] == "上海"
    assert answer["stations"][:2] == [
        {"id": "sh-01", "name": "上海新闻广播", "tag": "新闻"},
        {"id": "sh-02", "name": "交通广播", "tag": "路况出行"},
    ]
    assert len(answer["stations"]) == 6
    assert radio.run("radio-list", "sz")["stations"][-1]["id"] == "sz-03"
    assert radio.run("radio-list", "sh")["city"] == "sh"  # with no city: the saved one
    radio.run("radio-save", '{"city":"gz"}')
    assert radio.run("radio-list", "")["city"] == "gz"
    for bad, why in [("../etc", "bad_id"), ("sh; id", "bad_id"), ("zz", "no_such_city")]:
        assert radio.run("radio-list", bad)["error"] == why


def test_without_a_directory_the_five_national_stations_are_still_there(radio: Radio):
    radio.env["RADIO_DATA"] = str(radio.home / "nowhere")  # no directory there
    assert [c["id"] for c in radio.run("radio-cities")["cities"]] == ["nat"]
    stations = radio.run("radio-list", "nat")["stations"]
    assert [s["id"] for s in stations] == ["nat-01", "nat-02", "nat-03", "nat-04", "nat-05"]
    assert radio.run("radio-list", "bj")["error"] == "no_such_city"
    assert radio.run("radio-recent", "nat-03")["ok"] is True
    assert radio.run("radio-recent", "nat-99")["error"] == "no_such_station"


def test_radio_start_returns_at_once_and_the_same_station_again_changes_nothing(radio: Radio):
    assert radio.run("radio-state") == {"ok": False, "error": "no_state"}
    began = time.monotonic()
    first = radio.run("radio-start", "nat-01")
    assert first == {"ok": True, "changed": True, "phase": "buffering"}
    assert time.monotonic() - began < 3, "radio-start does not wait for the sound"
    assert radio.state()["phase"] == "buffering" and radio.pid("watch")
    heard = radio.playing()
    assert heard["phase"] == "playing" and heard["station"] == "nat-01"
    player = radio.pid("gst")
    played = radio.played()
    again = radio.run("radio-start", "nat-01")
    assert again == {"ok": True, "changed": False, "phase": "playing"}
    time.sleep(1)
    assert radio.pid("gst") == player and radio.played() > played, "the same player went on"
    other = radio.run("radio-start", "sh-04")
    assert other == {"ok": True, "changed": True, "phase": "buffering"}
    heard = radio.playing()
    assert heard["station"] == "sh-04" and heard["name"] == "动感101" and heard["city"] == "sh"
    assert radio.pid("gst") != player
    assert radio.run("radio-prefs")["station"] == "sh-04"
    assert radio.leftovers(), "the chain runs"


def test_a_bad_station_id_is_refused_and_changes_nothing(radio: Radio):
    radio.run("radio-start", "nat-01")
    radio.playing()
    player = radio.pid("gst")
    for bad in ["../x", "nat-01; id", "NAT-01", "", "a" * 40, "nat-01\nrm -rf /", "$(id)", "zz-99"]:
        answer = radio.run("radio-start", bad)
        assert answer["ok"] is False, bad
        assert answer["error"] in ("bad_id", "no_such_station"), bad
    assert radio.state()["station"] == "nat-01" and radio.pid("gst") == player
    assert radio.run("radio-recent", "x y")["error"] == "bad_id"
    assert radio.run("radio-roam", "5; id")["error"] == "bad_roam"


def test_radio_state_goes_buffering_then_playing_and_the_sound_flows(radio: Radio):
    assert radio.run("radio-pause")["error"] == "not_playing"
    assert radio.run("radio-resume")["error"] == "not_paused"
    radio.run("radio-start", "nat-01")
    assert radio.state()["phase"] == "buffering"
    state = radio.playing()
    assert state["station"] == "nat-01" and state["city"] == "nat" and state["idx"] == 1
    assert state["name"] == "中国之声" and state["tag"] == "新闻综合" and state["total"] == 5
    assert state["dial"] == "NATIONAL" and 88 <= state["fm"] <= 108 and state["err"] == ""
    assert radio.run("radio-state") == state
    frames = set()
    for _ in range(12):  # the scope's frame, ten times a second
        frames.add(json.loads((radio.work / "radio-vis.json").read_text())["seq"])
        time.sleep(0.1)
    assert 7 <= len(frames) <= 13, len(frames)
    frame = json.loads((radio.work / "radio-vis.json").read_text())
    assert len(frame["b"]) == 32 and len(frame["w"]) == 64 and max(frame["b"]) > 50
    assert radio.played() > BYTES_A_SECOND, "more than a second of sound reached the sink"
    assert radio.run("radio-recent")["items"][0]["id"] == "nat-01", "heard: remembered"


def test_radio_stop_leaves_no_process_of_the_radio_behind(radio: Radio):
    radio.run("radio-start", "nat-01")
    radio.playing()
    assert len(radio.leftovers()) >= 4
    answer = radio.run("radio-stop")
    assert answer == {"ok": True, "phase": "idle"}
    assert radio.state()["phase"] == "idle" and radio.state()["station"] == "nat-01"
    assert radio.leftovers() == []
    assert not (radio.work / "radio-vis.json").exists(), "no frame is left to draw"
    assert radio.run("radio-stop") == {"ok": True, "phase": "idle"}
    assert radio.pid("watch") is None
    # radio_stop.sh is what voice-start calls: the same end, said nothing, and
    # back soon enough to record after it.
    radio.run("radio-start", "nat-02")
    radio.playing()
    began = time.monotonic()
    done = subprocess.run(
        [SH, str(UNIFIED / "radio_stop.sh")],
        env=radio.env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert (done.returncode, done.stdout, done.stderr) == (0, "", ""), done.stderr
    assert time.monotonic() - began < 4
    assert radio.leftovers() == [] and radio.state()["phase"] == "idle"


def test_pause_stops_the_player_and_the_feeder_and_resume_lets_them_go_on(radio: Radio):
    radio.run("radio-start", "nat-01")
    radio.playing()
    time.sleep(0.5)
    chain = (radio.pid("gst"), radio.pid("feeder"), radio.pid("scope"))
    assert radio.run("radio-pause") == {"ok": True, "phase": "paused"}
    assert radio.state()["phase"] == "paused"
    assert Radio.stopped(chain[0]) and Radio.stopped(chain[1]), (
        "SIGSTOP to the player and the feeder"
    )
    assert not Radio.stopped(chain[2]), "the scope only waits for sound"
    # What was in the pipe when the player was stopped is read on by the sink;
    # the count is taken once it stands still (it moved from 32,000 to 44,800
    # bytes after 0.3 s in one run of three on 2026-12-15).
    heard = radio.played()
    for _ in range(20):
        time.sleep(0.3)
        now = radio.played()
        if now == heard:
            break
        heard = now
    time.sleep(11)  # longer than the watcher's ten seconds without a frame
    assert radio.state()["phase"] == "paused" and radio.played() == heard, "silence all along"
    chain_now = (radio.pid("gst"), radio.pid("feeder"), radio.pid("scope"))
    assert chain_now == chain, "a pause is not a stall: nothing was restarted"
    assert radio.run("radio-resume") == {"ok": True, "phase": "playing"}
    assert not Radio.stopped(chain[0]) and not Radio.stopped(chain[1]), "SIGCONT to both"
    radio.playing()
    time.sleep(1)
    assert radio.played() > heard + BYTES_A_SECOND, "the sound is back"
    assert radio.run("radio-resume") == {"ok": True, "phase": "playing"}  # twice is fine


def test_the_watcher_starts_the_chain_again_three_times_then_says_failed(radio: Radio):
    radio.run("radio-start", "nat-01")
    radio.playing()
    delays = []
    for attempt, backoff in enumerate((2, 5, 10), start=1):
        old = radio.pid("gst")
        os.kill(old, signal.SIGKILL)
        began = time.monotonic()
        radio.other_pid("gst", old, timeout=backoff + 6)
        delays.append(time.monotonic() - began)
        assert Radio.gone(old)
        if attempt == 1:
            assert radio.playing()["phase"] == "playing", "the sound is back by itself"
            assert radio.pid("watch"), "and the same watcher is still there"
    assert backoff == 10 and all(
        b <= d <= b + 5 for b, d in zip((2, 5, 10), delays, strict=True)
    ), delays
    old = radio.pid("gst")
    os.kill(old, signal.SIGKILL)
    failed = radio.wait_for(lambda s: s["phase"] == "failed", timeout=8)
    assert failed["err"] == "restarts" and failed["station"] == "nat-01"
    assert Radio.gone(old) and radio.pid("watch") is None and radio.leftovers() == []
    assert radio.run("radio-pause")["error"] == "not_playing"
    # and the station can be started again
    assert radio.run("radio-start", "nat-01")["changed"] is True
    radio.playing()


def test_a_player_that_stops_decoding_without_dying_is_replaced(radio: Radio):
    radio.run("radio-start", "nat-01")
    radio.playing()
    old = radio.pid("gst")
    os.kill(old, signal.SIGSTOP)  # hung: alive, and never a frame again
    began = time.monotonic()
    radio.other_pid("gst", old, timeout=20)
    delay = time.monotonic() - began
    assert 9 <= delay <= 16, f"{delay:.1f} s: ten seconds without a frame, then at once"
    radio.playing()
    assert Radio.gone(old)


def test_roaming_changes_the_city_after_its_minutes_and_at_once_on_request(radio: Radio):
    radio.env["RADIO_MINUTE"] = "1"  # a roaming minute is one second here
    assert radio.run("radio-roam", "next")["error"] == "not_playing"
    radio.run("radio-start", "nat-01")
    radio.playing()
    assert radio.run("radio-roam", "5") == {"ok": True, "roam": 5}
    assert radio.run("radio-prefs")["roam"] == 5
    time.sleep(2.5)  # half of its five minutes
    assert radio.state()["station"] == "nat-01"
    hopped = radio.wait_for(lambda s: s["city"] != "nat", timeout=6)
    assert hopped["station"] != "nat-01" and hopped["city"] != "nat"
    radio.playing()
    here = radio.state()["station"]
    began = time.monotonic()
    assert radio.run("radio-roam", "next") == {"ok": True, "roam": 5, "hop": 1}
    radio.wait_for(lambda s: s["station"] != here, timeout=4)
    assert time.monotonic() - began < 4, "at once, not after the minutes"
    assert radio.run("radio-roam", "0") == {"ok": True, "roam": 0}
    radio.playing()
    stayed = radio.state()["station"]
    time.sleep(6)  # longer than any of its minutes
    assert radio.state()["station"] == stayed
    assert radio.run("radio-prefs")["roam"] == 0


def test_radio_recent_keeps_ten_unique_stations_newest_first(radio: Radio):
    heard = [
        "nat-01",
        "nat-02",
        "nat-03",
        "nat-04",
        "nat-05",
        "bj-01",
        "bj-02",
        "sh-01",
        "sh-02",
        "sh-03",
        "gz-01",
    ]
    for station_id in heard:
        radio.run("radio-recent", station_id)
    items = radio.run("radio-recent", "nat-03")["items"]  # heard again: first now, once
    assert [i["id"] for i in items] == [
        "nat-03",
        "gz-01",
        "sh-03",
        "sh-02",
        "sh-01",
        "bj-02",
        "bj-01",
        "nat-05",
        "nat-04",
        "nat-02",
    ]
    assert items[0] == {"id": "nat-03", "name": "音乐之声", "city": "nat", "cname": "全国"}
    kept = json.loads((radio.data / "radio-recent.json").read_text())
    assert kept == {"items": [i["id"] for i in items]}
    assert radio.run("radio-recent")["items"] == items
    assert radio.run("radio-prefs")["recent"] == items
    assert radio.run("radio-recent", "zz-99")["error"] == "no_such_station"


def test_radio_save_and_radio_prefs_round_trip(radio: Radio):
    assert radio.run("radio-prefs") == {
        "ok": True,
        "city": "nat",
        "station": "",
        "roam": 0,
        "recent": [],
    }
    saved = radio.run("radio-save", '{"city":"bj","station":"bj-03","roam":30}')
    assert saved == {"ok": True, "city": "bj", "station": "bj-03", "roam": 30}
    assert radio.run("radio-prefs") == {
        "ok": True,
        "city": "bj",
        "station": "bj-03",
        "roam": 30,
        "recent": [],
    }
    assert json.loads((radio.data / "radio-prefs.json").read_text()) == {
        "city": "bj",
        "station": "bj-03",
        "roam": 30,
    }
    assert radio.run("radio-list", "")["city"] == "bj", "the saved city is the one listed"
    # what a save leaves out stays as it was
    assert radio.run("radio-save", '{"roam":5}') == {
        "ok": True,
        "city": "bj",
        "station": "bj-03",
        "roam": 5,
    }
    assert radio.run("radio-save", '{"station":"bj-01"}') == {
        "ok": True,
        "city": "bj",
        "station": "bj-01",
        "roam": 5,
    }
    for bad, why in [
        ("not json", "bad_json"),
        ("", "bad_json"),
        ('{"city":"../x"}', "bad_id"),
        ('{"city":"zz"}', "no_such_city"),
        ('{"station":"nat-99"}', "no_such_station"),
        ('{"station":"a b"}', "bad_id"),
        ('{"roam":7}', "bad_roam"),
        ('{"roam":true}', "bad_roam"),
    ]:
        assert radio.run("radio-save", bad)["error"] == why, bad
    assert radio.run("radio-roam", "7")["error"] == "bad_roam"
    assert radio.run("radio-prefs")["station"] == "bj-01", "a refused save saved nothing"


def test_radio_geoip_reads_the_city_from_the_two_text_shapes(radio: Radio):
    home = radio.home

    def lines(name: str, *text: str) -> str:
        (home / name).write_text("\n".join(text) + "\n")
        return str(home / name)

    ipip = lines("ipip", "当前 IP：1.2.3.4  来自于：中国 北京 北京  移动")
    cip = lines(
        "cip", "IP\t: 1.2.3.4", "地址\t: 中国  广东  深圳", "数据二\t: 广东省  深圳市  电信"
    )
    assert radio.run("radio-geoip", None, ipip) == {"ok": True, "city": "bj", "name": "北京"}
    assert radio.run("radio-geoip", None, lines("empty"), cip) == {
        "ok": True,
        "city": "sz",
        "name": "深圳",
    }
    shanghai = lines("sh", "当前 IP：1.2.3.4  来自于：中国 上海 上海 联通")
    assert radio.run("radio-geoip", None, shanghai) == {"ok": True, "city": "sh", "name": "上海"}
    guangzhou = lines("gz", "地址\t: 中国  广东  广州市")
    # one file is read with both parsers
    assert radio.run("radio-geoip", None, guangzhou) == {"ok": True, "city": "gz", "name": "广州"}
    harbin = lines("hrb", "当前 IP：1.2.3.4  来自于：中国 黑龙江 哈尔滨 电信")
    assert radio.run("radio-geoip", None, harbin) == {"ok": True, "city": "nat", "name": "全国"}
    assert radio.run("radio-geoip", None, lines("junk", "nothing here")) == {
        "ok": False,
        "error": "geo_failed",
        "city": "nat",
        "name": "全国",
    }


def test_pen_cmd_runs_the_radio_verbs_and_hands_them_the_hook_body(radio: Radio):
    shipped = radio.home / "shipped"
    shipped.mkdir()
    for script in [UNIFIED / "pen_cmd.sh", *SCRIPTS]:
        text = script.read_text()
        if script.name == "pen_cmd.sh":
            text = text.replace("WORK=/tmp/vibewand-pen-cmd", f"WORK={radio.work}")
        (shipped / script.name).write_text(text)
        (shipped / script.name).chmod(0o755)  # the batch's make.sh does the same
    radio.run("radio-save", '{"city":"bj","station":"bj-01"}')
    (radio.work / "radio-list.in").write_text("sh")  # what the hook saves of the body
    done = subprocess.run(
        [SH, str(shipped / "pen_cmd.sh"), "radio-list"],
        env=radio.env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert done.returncode == 0 and done.stderr == "", done.stderr
    answer = json.loads(done.stdout)
    assert answer["city"] == "sh" and answer["stations"][0]["id"] == "sh-01"
    assert (
        subprocess.run(
            [SH, str(shipped / "pen_cmd.sh"), "radio-nothing"],
            env=radio.env,
            capture_output=True,
            text=True,
        ).stdout.strip()
        == '{"ok":false,"error":"unknown_verb"}'
    )
    assert (
        subprocess.run(
            [SH, str(shipped / "radio_stop.sh")], env=radio.env, capture_output=True, text=True
        ).stdout
        == ""
    ), "radio_stop.sh, for voice-start, prints nothing"


# ---- the files themselves ----


def test_the_radio_scripts_are_posix_for_the_pens_busybox_ash():
    for script in SCRIPTS:
        text = script.read_text()
        assert script.stat().st_size < USB_LIMIT, script.name
        code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        for bashism in (
            r"^\s*local\s",
            r"^\s*(declare|typeset)\s",
            r"\[\[ ",
            r"\$'",
            r"&>",
        ):
            assert not re.search(bashism, code, re.M), (script.name, bashism)
        for shell in {"/bin/sh", shutil.which("dash")} - {None}:
            done = subprocess.run([shell, "-n", str(script)], capture_output=True, text=True)
            assert (done.returncode, done.stderr) == (0, ""), (script.name, done.stderr)
    if shutil.which("shellcheck"):
        done = subprocess.run(
            ["shellcheck", "-s", "sh", "-S", "warning", *map(str, SCRIPTS)],
            capture_output=True,
            text=True,
        )
        assert (done.returncode, done.stdout) == (0, ""), done.stdout


def test_the_player_is_asked_for_what_the_pens_gst_launch_links():
    library = "\n".join(
        line for line in read("radio_lib.sh").splitlines() if not line.lstrip().startswith("#")
    )
    caps = "audio/x-raw,format=S16LE,rate=$RATE,channels=1"
    assert f'"$GST" $R_GST_HEAD "{caps}" $R_GST_TAIL |' in library
    for word in [
        "fdsrc",
        "queue2 max-size-bytes=2097152",
        "decodebin",
        "audioconvert",
        "audioresample",
        "tee name=t t. ! queue ! alsasink t. ! queue ! fdsink fd=1",
    ]:
        assert word in library, word
    # Measured on the pen on 2026-12-15: with S16_LE, aplay's name for it, gst-launch refuses.
    assert "S16_LE" not in library


def test_the_hook_gets_one_radio_line_in_pen_cmd_and_nothing_else_changes():
    dispatcher = read("pen_cmd.sh")
    line = '    radio-*) exec "$UNIFIED/radio_once.sh" "$verb" ;;'
    assert dispatcher.count(line) == 1
    body = dispatcher[dispatcher.index('verb="${1:-health}"') :]
    assert body.index(line) < body.index("    *)\n"), "before the catch-all"
    # The one line names the radio twice; and, once the play was integrated, the
    # speech's recording names radio_stop.sh once, because it stops the radio first,
    # and the translation's recording does the same before its first recording.
    assert body.count("radio") == 4, "the radio's line, radio_stop.sh before voice and tr starts"
    assert (
        '[ "$verb" != voice-start ] || { "$UNIFIED/radio_stop.sh" >/dev/null 2>&1; sleep 0.3; }'
        in body
    )
    assert (
        '[ "$verb" != tr-start ] || { "$UNIFIED/radio_stop.sh" >/dev/null 2>&1; sleep 0.3; }'
        in body
    )


# ---- the pages ----

GLYPHS = r"[\u2300-\u23ff\u25a0-\u27bf\u2b00-\u2bff\U0001f000-\U0001faff]"
SKELETON = [
    "import QtQuick 2.9",
    'import "qrc:/sogou/qmls/AppUI"',
    'import "qrc:/sogou/qmls/settings"',
    'import "PenKit.js" as Kit',
    "width: AppTheme.currentTheme.var_screen_width",
    "height: AppTheme.currentTheme.var_screen_height",
    "property bool slidePopEnabled: true",
    "property bool hideStockStatusBar: true",
    "PenSettings.pageStack.pop()",
]
PICKER = 'PenSettings.pageStack.push(Qt.resolvedUrl("RadioCityPage.qml"))'
TWO_BARS = r"Item\s*\{\s*id: pauseBars.*?Rectangle\s*\{[^}]*\}\s*Rectangle\s*\{[^}]*\}"


def posts(name: str) -> set:
    return set(re.findall(r'Kit\.post\("([a-z0-9-]+)"', read(name)))


@pytest.mark.parametrize("name", PAGES)
def test_the_radio_pages_are_javascript_5_for_the_pens_qt_5_9(name):
    assert not ES6.search(read(name)), name


def test_the_radio_pages_are_pages_of_the_stock_stack_that_never_stop_the_radio():
    for name in PAGES:
        page = read(name)
        assert (UNIFIED / name).stat().st_size < USB_LIMIT, name
        for skeleton in SKELETON:
            assert skeleton in page, (name, skeleton)
        # The radio outlives its page: nothing in a page ends it, on a tap or on destruction.
        assert "radio-stop" not in page and "onDestruction" not in page, name
        assert "http://" not in page and "ttsManager" not in page, name
        # The pen's font is not known to have these: no emoji, no transport glyphs, no triangles.
        assert not re.search(GLYPHS, page), name
        # Each poll reads a state file through the kit, only while the page shows, 12 a second.
        a_second = 0
        for timer in re.findall(r"Timer\s*\{(.*?)\n\s{4}\}", page, re.S):
            if "Kit.readState" in timer:
                assert "visible" in timer, (name, timer)
                a_second += 1000 // int(re.search(r"interval:\s*(\d+)", timer)[1])
        assert a_second <= 12, (name, a_second)
        if name == "RadioPage.qml":
            assert a_second == 11, "the state once and the frame ten times a second"


def test_the_pages_talk_to_the_pen_through_the_radio_verbs_the_dispatcher_knows():
    known = set(re.findall(r"\n    (radio-[a-z]+)\)", read("radio_once.sh")))
    assert known == {
        "radio-cities",
        "radio-list",
        "radio-start",
        "radio-stop",
        "radio-pause",
        "radio-resume",
        "radio-state",
        "radio-prefs",
        "radio-save",
        "radio-recent",
        "radio-roam",
        "radio-geoip",
    }
    for name in PAGES:
        called = posts(name)
        assert called, name
        assert called <= known, (name, called - known)
        reads = set(re.findall(r'Kit\.readState\("([a-z0-9-]+)"', read(name)))
        assert reads <= {"radio-state", "radio-vis"}, (name, reads)
    assert PICKER in read("RadioPage.qml"), "the listening page opens the picker"


def test_the_listening_page_shows_what_the_design_shows():
    page = read("RadioPage.qml")
    for shown in [
        "正在缓冲电台",
        "正在播放",
        "已暂停",
        "连接失败，试试下一个电台",
        "信号弱",
        "上一台",
        "下一台",
        "暂停",
        "继续",
        "换城市",
        "漫游",
        "换一个",
    ]:
        assert shown in page, shown
    # The pause mark is two bars drawn as rectangles. A bar is four of the scope's bands.
    assert re.search(TWO_BARS, page, re.S), "the pause mark is two rectangles"
    assert re.search(r"\[\w+ \* 4", page), "b[k * 4 + j]: four bands a bar"
    assert re.search(r"\bf\.b\b", page) and re.search(r"\bf\.w\b", page)
    assert "globalManager.curTime" in page and "globalManager.batPercent" in page
    assert "devManager.setVolume" in page and "configManager.volume" in page
    assert 'property string startMode: ""' in page, "another page can open it on a station"


def test_the_picker_page_shows_what_the_design_shows():
    page = read("RadioCityPage.qml")
    for shown in ["选城市", "自动定位", "最近", "播放"]:
        assert shown in page, shown
    assert 'Kit.post("radio-geoip", "",' in page
    assert 'Kit.post("radio-save", \'{"city":"' in page, "the city tapped is the one to open on"
