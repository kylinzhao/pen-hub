"""The recorder on the pen: `pen-unified/recorder_once.sh`.

The helper runs here the way it runs on the pen, under `sh`, with every tool it
calls and every path it writes taken from the environment. arecord writes what
6 s of sound would be and then stays until it is killed; lame copies its input
into the file named last, a moment after its input ends, as the real one writes
its last frames; date also reads a file's mtime the way BusyBox's does; df and
ip answer from a knob, and sharehttpd is a sleep that remembers its arguments.
What is checked is what the hook reads back: one line of JSON an answer, the
files in the recordings directory, and what is left running.

The stubs are written once a session and run once before any test uses them: on a
Mac with endpoint security the first run of a new program waits for the scan.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pytest

from tests.test_unified import ES6, ROOT, UNIFIED

HELPER = UNIFIED / "recorder_once.sh"
# What arecord made of 6.08 s of speech on the pen: 24,336 bytes at 32 kbps.
SOUND = b"x" * 24336
ROOM = 400 * 1024  # KB free on an untouched pen
WARM = '[ -n "${STUB_WARM:-}" ] && exit 0\n'
STUBS = {
    # Each stub says what it is the way a process does on Linux, in its cmdline,
    # and none of them execs another program away: the helper tells its own
    # processes from anything else by that first word.
    "arecord": WARM
    + """echo $$ >"$STUB_DIR/arecord.pid"
mkdir -p "$PROC/$$" && printf '%s\\0-q\\0' "$0" >"$PROC/$$/cmdline"
head -c "${ARECORD_BYTES:-24336}" /dev/zero | tr '\\0' x
while :; do sleep 1; done
""",
    "lame": WARM
    + """mkdir -p "$PROC/$$" && printf '%s\\0-r\\0' "$0" >"$PROC/$$/cmdline"
for last; do :; done
cat >"$last.part"
sleep "${LAME_LINGER:-0.2}"
cp "$last.part" "$last" && rm "$last.part"
""",
    # BusyBox's `date -r FILE` is the mtime of FILE. The Mac's date and GNU's
    # read -r differently, so the stub asks stat.
    "date": WARM
    + """if [ "$1" = "-r" ]; then
    /usr/bin/stat -c %Y "$2" 2>/dev/null || exec /usr/bin/stat -f %m "$2"
fi
exec /bin/date "$@"
""",
    # The room left is the Available column of `df -k`'s second line.
    "df": WARM
    + """echo "Filesystem 1K-blocks Used Available"
echo "/dev/x 1000 10 $(cat "$STUB_DIR/free.kb" 2>/dev/null || echo 409600) /rec"
""",
    # wlan0's address the way `ip -4 -o addr show wlan0` prints it; nothing off Wi-Fi.
    "ip": WARM
    + """[ -s "$STUB_DIR/wlan.ip" ] && echo "wlan0 inet $(cat "$STUB_DIR/wlan.ip")/24 scope wlan0"
exit 0
""",
    "iw": WARM + 'echo "iw $*" >>"$STUB_DIR/calls.log"\n',
    # pidof, the way BusyBox names a program: every process whose name is the
    # stub's (the stub's own path ends in it).
    "pidof": WARM + 'pgrep -f "$(dirname "$0")/$1" || true\n',
    "sharehttpd": WARM
    + """echo "sharehttpd $*" >>"$STUB_DIR/calls.log"
echo $$ >"$STUB_DIR/sharehttpd.pid"
mkdir -p "$PROC/$$" && printf '%s\\0%s\\0' "$0" "$1" >"$PROC/$$/cmdline"
while :; do sleep 1; done
""",
}


@pytest.fixture(scope="session")
def stubs(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("stubs")
    for name, body in STUBS.items():
        path = root / name
        path.write_text(f"#!/bin/sh\n{body}", encoding="utf-8")
        path.chmod(0o755)
        subprocess.run([str(path)], env={**os.environ, "STUB_WARM": "1"}, check=True, timeout=60)
    return root


class Pen:
    """The helper, the directories it writes and the knobs of its stubs."""

    def __init__(self, root: Path, stubs: Path) -> None:
        self.rec = root / "recordings"
        self.rec.mkdir()
        self.knobs = root / "knobs"
        self.knobs.mkdir()
        self.work = root / "work"
        self.proc = root / "proc"
        self.proc.mkdir()
        self.env = {
            "PATH": os.defpath,
            "STUB_DIR": str(self.knobs),
            "WORK": str(self.work),
            "PROC": str(self.proc),
            "REC_DIR": str(self.rec),
            "UNIFIED": str(root / "unified"),
            "SPACE_WATCH": "0.2",
            "ARECORD": str(stubs / "arecord"),
            "LAME": str(stubs / "lame"),
            "DATE": str(stubs / "date"),
            "DF": str(stubs / "df"),
            "IPCMD": str(stubs / "ip"),
            "IW": str(stubs / "iw"),
            "PIDOF": str(stubs / "pidof"),
            "SHAREHTTPD": str(stubs / "sharehttpd"),
        }

    def run(self, verb: str, *args: str, env: dict | None = None) -> dict:
        """One call of the helper, as the hook makes it: its one line of JSON."""
        proc = subprocess.run(
            ["sh", str(HELPER), verb, *args],
            env={**self.env, **(env or {})},
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert proc.stderr == "", f"{verb} said on stderr: {proc.stderr}"
        assert proc.stdout.count("\n") == 1 and proc.stdout.endswith("\n"), proc.stdout
        return json.loads(proc.stdout)

    def start(self) -> dict:
        return self.run("rec-start")

    def stop(self) -> dict:
        return self.run("rec-stop")

    def state(self) -> dict:
        return self.run("rec-state")

    def share_on(self) -> dict:
        return self.run("rec-share-on")

    def index(self) -> list[tuple[str, ...]]:
        path = self.rec / "index.tsv"
        return (
            [tuple(line.split("\t")) for line in path.read_text().splitlines()]
            if path.is_file()
            else []
        )

    def file(self, ident: str, data: bytes = SOUND) -> None:
        """A finished recording, the way the helper leaves it."""
        (self.rec / f"{ident}.mp3").write_bytes(data)
        with (self.rec / "index.tsv").open("a") as index:
            index.write(f"{ident}\t{ident}.mp3\t1797257453\t{len(data) // 4000}\t{len(data)}\n")

    def calls(self, program: str) -> list[list[str]]:
        path = self.knobs / "calls.log"
        lines = path.read_text().splitlines() if path.is_file() else []
        return [line.split() for line in lines if line.startswith(f"{program} ")]

    def set_room(self, kb: int) -> None:
        (self.knobs / "free.kb").write_text(str(kb))

    def set_wifi(self, address: str = "") -> None:
        (self.knobs / "wlan.ip").write_text(address)

    def wait_until(self, holds, timeout: float = 10.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if holds():
                return True
            time.sleep(0.1)
        return holds()

    def wait_for_sound(self) -> None:
        """arecord has written its sound and lame has taken it."""
        parts = list(self.rec.glob("*.mp3.part"))
        assert self.wait_until(lambda: parts and parts[0].stat().st_size == len(SOUND)), (
            "no sound arrived"
        )

    def wait_for_sound_gone(self) -> None:
        """lame has written the file: the recording is on disk, whole."""
        assert self.wait_until(lambda: not list(self.rec.glob("*.part"))), "lame never finished"

    def wait_for_line(self, ident: str) -> tuple[str, ...]:
        """The recording's line in the table. It comes with the first call of the helper
        after the recording has ended and lame has written the file."""

        def filed() -> bool:
            self.state()
            return any(line[0] == ident for line in self.index())

        assert self.wait_until(filed)
        return [line for line in self.index() if line[0] == ident][0]

    def stub_pid(self, stub: str) -> int:
        return int((self.knobs / f"{stub}.pid").read_text())

    def alive(self, pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    def release(self) -> None:
        """Whatever a test left recording or serving is killed, the stubs' own way."""
        for stub in ("arecord", "sharehttpd"):
            pid_file = self.knobs / f"{stub}.pid"
            if pid_file.is_file() and self.alive(int(pid_file.read_text())):
                os.kill(int(pid_file.read_text()), signal.SIGKILL)


@pytest.fixture
def pen(tmp_path, stubs) -> Pen:
    pen = Pen(tmp_path, stubs)
    yield pen
    pen.release()


def test_the_helper_is_posix_sh_for_the_pens_busybox_ash():
    subprocess.run(["sh", "-n", str(HELPER)], check=True)
    dash = shutil.which("dash")
    if dash:
        subprocess.run([dash, "-n", str(HELPER)], check=True)


def test_a_start_and_a_stop_leave_an_mp3_and_a_line_whose_length_is_the_clock_s(pen):
    before = time.monotonic()
    started = pen.start()
    assert started == {"ok": True, "id": started["id"], "rec": True}
    assert re.fullmatch(r"[0-9]{8}T[0-9]{6}", started["id"]), started
    pen.wait_for_sound()
    time.sleep(2.1)
    asked = time.monotonic() - before
    stopped = pen.stop()
    answered = time.monotonic() - before

    assert set(stopped) == {"ok", "id", "dur", "bytes"}
    assert stopped["id"] == started["id"]
    # The clock ran from the start until lame had written the last frame: after
    # the stop was asked, before its answer came. A loaded Mac stretches both.
    assert asked - 1 <= stopped["dur"] <= answered + 1, (stopped["dur"], asked, answered)
    assert stopped["dur"] < 6 or answered >= 6, (
        "24,336 bytes would be 6 s: the length is the clock's"
    )
    assert stopped["bytes"] == len(SOUND)
    assert (pen.rec / f"{started['id']}.mp3").read_bytes() == SOUND

    id_, file, start, dur, size = pen.index()[0]
    assert len(pen.index()) == 1
    assert (id_, file, int(size)) == (started["id"], f"{started['id']}.mp3", len(SOUND))
    assert int(dur) == stopped["dur"]
    assert abs(int(start) - time.time()) < 60, "start is the epoch second the recording began"


def test_a_second_start_answers_recording_and_leaves_the_one_recording(pen):
    first = pen.start()
    pen.wait_for_sound()

    assert pen.start() == {"ok": False, "error": "recording"}
    time.sleep(1.2)
    stopped = pen.stop()

    assert stopped["ok"] is True and stopped["id"] == first["id"]
    assert stopped["dur"] >= 1, "the first recording kept running"
    assert sorted(path.name for path in pen.rec.iterdir()) == [f"{first['id']}.mp3", "index.tsv"]
    assert len(pen.index()) == 1
    assert not pen.alive(pen.stub_pid("arecord")), "nothing is left recording"


def test_a_stop_with_nothing_running_answers_not_recording(pen):
    assert pen.stop() == {"ok": False, "error": "not_recording"}
    assert pen.index() == []


def test_the_state_tells_whether_one_runs_for_how_long_and_what_is_filed(pen):
    idle = pen.state()
    assert idle == {
        "ok": True,
        "rec": False,
        "sec": 0,
        "count": 0,
        "bytes": 0,
        "free": ROOM * 1024,
        "share": {"on": False, "error": "no_wifi"},
    }

    began = time.monotonic()
    pen.start()
    pen.wait_for_sound()
    time.sleep(2.1)
    running = pen.state()
    assert running["rec"] is True
    # It counts whole seconds of the clock from the start: at least one has
    # passed, and never more than the time that went by, round to round.
    assert 1 <= running["sec"] <= time.monotonic() - began + 1, running
    assert (running["count"], running["bytes"]) == (0, 0), "the running one is not filed yet"

    pen.stop()
    filed = pen.state()
    assert (filed["rec"], filed["sec"], filed["count"], filed["bytes"]) == (False, 0, 1, len(SOUND))


def test_a_recording_that_died_by_itself_is_filed_and_forgotten(pen):
    # Something else killed the arecord: a crash, a kill by hand.
    started = pen.start()
    pen.wait_for_sound()
    time.sleep(1.2)
    os.kill(pen.stub_pid("arecord"), signal.SIGTERM)

    line = pen.wait_for_line(started["id"])

    assert line[:2] == (started["id"], f"{started['id']}.mp3")
    assert int(line[3]) >= 1
    assert pen.state()["count"] == 1, "filed once"
    assert pen.start()["ok"] is True, "the pen records again"


def test_the_recording_survives_the_hangup_of_the_shell_that_started_it(pen):
    # Under adb the shell that ran rec-start is hung up when its call ends. On the
    # real pen that killed a plain background pipeline five seconds in (2026-12-15).
    pen.start()
    pen.wait_for_sound()
    arecord, lame = (int(pid) for pid in (pen.work / "rec.pid").read_text().split())

    for pid in (arecord, lame):
        os.kill(pid, signal.SIGHUP)

    assert pen.wait_until(lambda: not pen.alive(arecord) or not pen.alive(lame), 0.5) is False
    assert pen.state()["rec"] is True
    stopped = pen.stop()
    assert (stopped["ok"], stopped["bytes"]) == (True, len(SOUND))
    assert (pen.rec / f"{stopped['id']}.mp3").read_bytes() == SOUND


def test_a_stale_pid_that_another_process_owns_now_is_not_ours_and_is_left_alone(pen):
    # The pen died or the recording was killed, hours passed, and the number of that
    # pid came round again to something else (a sleeper from this test).
    bystander = subprocess.Popen(["sleep", "300"])
    pen.work.mkdir(exist_ok=True)
    try:
        (pen.work / "rec.pid").write_text(f"{bystander.pid}\n{bystander.pid}\n")
        (pen.work / "rec.id").write_text("20261214T221053")
        (pen.work / "rec.start").write_text("1797257453")

        assert pen.state()["rec"] is False, "a pid alone does not make a recording"
        assert pen.stop() == {"ok": False, "error": "not_recording"}
        assert bystander.poll() is None, "the helper signalled a process that is not its own"
    finally:
        bystander.kill()
        bystander.wait()


def test_a_microphone_that_cannot_be_opened_is_said_so_and_not_covered_by_an_ok(pen):
    # A chat or a memo is recording: the pen has one microphone, and arecord
    # exits at once when it cannot have it.
    dead = pen.knobs / "arecord-busy"
    dead.write_text(
        '#!/bin/sh\nmkdir -p "$PROC/$$"\nprintf "%s\\0-q\\0" "$0" >"$PROC/$$/cmdline"\nexit 1\n'
    )
    dead.chmod(0o755)

    started = pen.run("rec-start", env={"ARECORD": str(dead)})

    assert started == {"ok": False, "error": "no_mic"}
    assert pen.state()["rec"] is False
    assert sorted(path.name for path in pen.rec.iterdir()) == ["index.tsv"], "nothing is left of it"


def test_a_stop_tapped_right_after_the_recording_ended_by_itself_says_it_is_kept(pen):
    started = pen.start()
    pen.wait_for_sound()
    time.sleep(1.2)
    os.kill(pen.stub_pid("arecord"), signal.SIGTERM)
    pen.wait_for_sound_gone()

    stopped = pen.stop()

    assert stopped["ok"] is True and stopped["id"] == started["id"]
    assert stopped["dur"] >= 1
    assert (pen.rec / f"{started['id']}.mp3").read_bytes() == SOUND
    assert len(pen.index()) == 1


def test_the_voice_pages_no_longer_stop_every_arecord_on_the_pen():
    # They used to. That ended a recording of the recorder without a word.
    voice = (UNIFIED / "voice_once.sh").read_text(encoding="utf-8")

    assert "killall -q arecord" not in voice
    assert 'kill "$(cat "$REC_PID" 2>/dev/null)"' in voice


def test_no_recording_starts_under_20_mb_left(pen):
    pen.set_room(20479)

    assert pen.start() == {"ok": False, "error": "low_space"}
    assert pen.state()["rec"] is False

    pen.set_room(20480)
    assert pen.start()["rec"] is True


def test_a_recording_ends_by_itself_when_the_room_runs_out(pen):
    started = pen.start()
    pen.wait_for_sound()
    pen.set_room(20479)

    assert pen.wait_until(lambda: not pen.state()["rec"]), "kept recording with no room"
    assert pen.wait_for_line(started["id"])[0] == started["id"], "what was heard is kept"

    pen.set_room(20479)
    assert pen.start() == {"ok": False, "error": "low_space"}, "the next one waits for room"


def test_an_mp3_with_no_line_gets_one_from_its_bytes(pen):
    # The pen died while recording: after a reboot nothing is held but the file.
    (pen.rec / "20261214T221053.mp3").write_bytes(SOUND)
    (pen.rec / "20261214T221059.mp3").write_bytes(b"x" * 100)
    (pen.rec / "notes.mp3").write_bytes(SOUND)

    state = pen.state()

    assert state["count"] == 1
    id_, file, start, dur, size = pen.index()[0]
    assert (id_, file, dur, size) == (
        "20261214T221053",
        "20261214T221053.mp3",
        str(len(SOUND) * 8 // 32000),
        str(len(SOUND)),
    )
    assert abs(int(start) - time.time()) < 60, "start is the file's own time"
    assert not (pen.rec / "20261214T221059.mp3").exists(), "under a frame is no recording"
    assert (pen.rec / "notes.mp3").is_file(), "a file that is not ours is left alone"


def test_the_list_is_the_newest_first_and_at_most_sixty(pen):
    for second in range(65):
        pen.file(f"20261214T0000{second // 10}{second % 10}", bytes([second]) * 1000)

    listed = pen.run("rec-list")

    assert listed["count"] == 65
    assert listed["total_bytes"] == 65000
    assert listed["free"] == ROOM * 1024
    assert [row["id"] for row in listed["recordings"]] == [
        f"20261214T0000{second // 10}{second % 10}" for second in range(64, 4, -1)
    ]
    assert listed["recordings"][0] == {
        "id": "20261214T000064",
        "t": 1797257453,
        "dur": 0,
        "bytes": 1000,
    }
    assert len(listed["recordings"]) == 60, "the hook answers at most 8 KB"


def test_the_list_of_nothing_is_empty(pen):
    assert pen.run("rec-list") == {
        "ok": True,
        "count": 0,
        "total_bytes": 0,
        "free": ROOM * 1024,
        "recordings": [],
    }


def test_delete_removes_the_file_and_the_line_by_argument_or_by_body(pen):
    pen.file("20261214T221053")
    pen.file("20261214T221400")

    assert pen.run("rec-delete", "20261214T221053") == {"ok": True}
    assert [line[0] for line in pen.index()] == ["20261214T221400"]
    assert not (pen.rec / "20261214T221053.mp3").exists()

    (pen.work / "rec-delete.in").write_text("20261214T221400")
    assert pen.run("rec-delete") == {"ok": True}
    assert pen.index() == []
    assert not (pen.rec / "20261214T221400.mp3").exists()


def test_delete_refuses_what_is_not_a_filed_recording_and_the_one_that_runs(pen):
    for missing in ["20261214T221053", "", "../index", "/etc/passwd", "notes"]:
        assert pen.run("rec-delete", missing) == {"ok": False, "error": "unknown_id"}, missing
    assert (pen.rec / "index.tsv").read_text() == ""

    started = pen.start()
    pen.wait_for_sound()

    assert pen.run("rec-delete", started["id"]) == {"ok": False, "error": "recording"}
    assert pen.state()["rec"] is True, "the recording was not touched"


def test_share_on_gives_the_url_of_the_pen_on_its_wifi_and_off_stops_the_server(pen):
    assert pen.share_on() == {
        "ok": False,
        "error": "no_wifi",
        "share": {"on": False, "error": "no_wifi"},
    }

    pen.set_wifi("192.168.179.137")
    on = pen.share_on()

    token = re.fullmatch(r"http://192\.168\.179\.137/([0-9]{8})/", on["share"]["url"])[1]
    assert on == {"ok": True, "share": {"on": True, "url": f"http://192.168.179.137/{token}/"}}
    assert pen.state()["share"] == on["share"]
    assert pen.share_on() == on, "twice with one address is one server and the same URL"
    assert pen.calls("sharehttpd") == [
        [
            "sharehttpd",
            "192.168.179.137",
            "80",
            token,
            str(pen.rec),
            str(Path(pen.env["UNIFIED"]) / "share-index.html"),
            "900",
        ]
    ]
    assert pen.calls("iw") == [["iw", "dev", "wlan0", "set", "power_save", "off"]]

    assert pen.run("rec-share-off") == {"ok": True, "share": {"on": False}}
    assert not pen.alive(pen.stub_pid("sharehttpd")), "the server is gone"

    assert pen.share_on()["share"]["on"] is True
    assert len(pen.calls("sharehttpd")) == 2, "off, then on again, starts it once more"


def test_a_new_address_restarts_the_server_with_a_new_token(pen):
    pen.set_wifi("192.168.179.137")
    first = pen.share_on()["share"]
    assert first == {"on": True, "url": first["url"]}
    assert first["url"].startswith("http://192.168.179.137/")
    pid = pen.stub_pid("sharehttpd")

    pen.set_wifi("10.148.7.137")
    second = pen.share_on()["share"]

    assert second == {"on": True, "url": second["url"]}
    assert second["url"].startswith("http://10.148.7.137/")
    assert not pen.alive(pid), "the server on the old address is gone"
    assert len(pen.calls("sharehttpd")) == 2


def test_a_server_whose_pid_file_was_lost_is_still_known_and_can_be_stopped(pen):
    pen.set_wifi("192.168.179.137")
    first = pen.share_on()["share"]
    pid = pen.stub_pid("sharehttpd")

    os.remove(pen.work / "share.pid")  # another script cleaned the work directory

    assert pen.share_on() == {
        "ok": True,
        "share": first,
    }, "found by its name: the same server, and the same address for the phone"
    assert pen.alive(pid)
    assert len(pen.calls("sharehttpd")) == 1

    assert pen.run("rec-share-off") == {"ok": True, "share": {"on": False}}
    assert not pen.alive(pid), "stopped by its name, so the port is never left to it"
    assert pen.state()["share"] == {"on": False}


def test_share_on_without_the_server_answers_no_server(pen):
    pen.set_wifi("192.168.179.137")

    assert pen.run("rec-share-on", env={"SHAREHTTPD": str(pen.rec / "no-such-server")}) == {
        "ok": False,
        "error": "no_server",
        "share": {"on": False, "error": "no_server"},
    }
    assert pen.calls("sharehttpd") == []


def test_an_unknown_verb_and_a_lost_disk_are_answered(pen, tmp_path):
    assert pen.run("rec-nothing") == {"ok": False, "error": "unknown_verb"}
    (tmp_path / "file").write_text("a recordings directory that cannot be made")
    lost = pen.run("rec-state", env={"REC_DIR": f"{tmp_path}/file/recordings"})
    assert lost == {"ok": False, "error": "no_disk"}


def test_the_page_asks_the_pen_only_and_opens_from_a_card_of_the_home():
    page = (UNIFIED / "RecorderPage.qml").read_text(encoding="utf-8")

    assert not ES6.search(page)
    assert "http://127.0.0.1:18791/" in page
    assert "ttsManager.play(" not in page
    assert "PenSettings.pageStack.pop()" in page
    assert "hideStockStatusBar: true" in page

    verbs = set(re.findall(r'"(rec-[a-z-]+)"', page))
    assert verbs == {"rec-state", "rec-start", "rec-stop", "rec-share-on", "rec-share-off"}
    for verb in verbs:  # the hook takes [a-z0-9-], 23 characters at most
        assert len(verb) <= 23 and re.fullmatch(r"[a-z0-9-]+", verb), verb
    dispatcher = (UNIFIED / "pen_cmd.sh").read_text(encoding="utf-8")
    assert 'rec-*)\n        exec "$UNIFIED/recorder_once.sh" "$verb"\n' in dispatcher

    home = (UNIFIED / "CastleHome.qml").read_text(encoding="utf-8")
    # The recorder is the first card of the home's second page, the size of a
    # tile: the owner rejected its 34×15 pill on 2026-12-15 (“点也点不到”).
    card = re.search(
        r'\["RecorderPage\.qml",\s+"录音",\s+"",\s+\d+,\s+\d+,\s+(\d+),\s+(\d+),\s+"record",\s+(\d+)\]',
        home,
    )
    assert card, "a card of the second page"
    w, h, size = (int(group) for group in card.groups())
    assert w >= 95 and h >= 44 and size >= 16, (w, h, size)
    assert "PenSettings.pageStack.push(Qt.resolvedUrl(home.cards[i][0]))" in home
    assert not re.search(r"Rectangle \{\n        x: 42\n        y: 3\n", home), "no pill"


def test_recorder_1_is_unified_1_under_a_name_of_its_own_so_its_rollback_is_narrow():
    # The same bytes go on the pen, but `rollback recorder-1` gives back the castle
    # home and the dispatcher of before and takes four files away; the single
    # system stays, and the recordings on the pen are never touched.
    batches = ROOT / "pen-batches"
    mine, whole = batches / "recorder-1", batches / "unified-1"

    lines = [
        line.split("|")
        for line in (mine / "manifest").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    # recorder-1 stays the twenty-one lines of the trunk's batch (the single
    # system, the recorder's four and the plan's two); unified-1 has grown
    # since (the engine and the music room), so every line of recorder-1 has to
    # be a line of unified-1 still, with the same bytes, target and mode.
    whole_lines = {
        (name.strip(), path.strip(), mode.strip())
        for name, path, mode in (
            line.split("|")
            for line in (whole / "manifest").read_text().splitlines()
            if line and not line.startswith("#")
        )
    }
    assert len(lines) == 21
    for name, path, mode in lines:
        assert (name.strip(), path.strip(), mode.strip()) in whole_lines, name
        assert (mine / name.strip()).read_bytes() == (whole / name.strip()).read_bytes(), name
    for name in ["recorder_once.sh", "sharehttpd", "RecorderPage.qml", "share-index.html"]:
        assert f"| /userdata/vibewand/unified/{name} |" in (mine / "manifest").read_text()
    for probe in ["recorder_once.sh", '/sharehttpd" 127.0.0.1 18799', "rec-share-on", "rec-stop"]:
        assert probe in (mine / "check.sh").read_text(), probe
        assert probe in (whole / "check.sh").read_text(), probe

    after = (mine / "after-rollback.sh").read_text()
    assert "recordings" not in after
    assert "rm -rf" not in after


def test_recorder_2_holds_the_recorders_own_files_and_never_another_pages():
    # For a pen that carries another session's unified-1: a whole unified-1 from
    # this branch would put that session's speech files back to trunk's.
    batches = ROOT / "pen-batches"
    mine, whole = batches / "recorder-2", batches / "recorder-1"

    lines = [
        line.split("|")
        for line in (mine / "manifest").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    assert [name.strip() for name, *_ in lines] == [
        "recorder_once.sh",
        "sharehttpd",
        "RecorderPage.qml",
        "CastleHome.qml",
        "voice_once.sh",
    ]
    assert all(
        "| /userdata/vibewand/unified/" in line
        for line in (mine / "manifest").read_text().splitlines()
        if line and not line.startswith("#")
    )
    for name, *_ in lines:
        assert (mine / name.strip()).read_bytes() == (whole / name.strip()).read_bytes(), name
    assert not (mine / "pen_cmd.sh").exists()
    assert "recordings" not in (mine / "after-rollback.sh").read_text()
