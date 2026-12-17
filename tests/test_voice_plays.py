"""The plays of the pen's own ground that speak and listen (docs/research/plays/games.md 9):
the helpers `pen-unified/sums_once.sh` and `pen-unified/recite_once.sh` with the
microphone and the hub stubbed; the hub's own route they post to, with the real hub; what
`VoiceKit.js` makes of what was heard; and the data files `scripts/bake_poems.py` bakes.

The helpers run here the way they run on the pen, under `sh`, with every tool they call
and every path they write taken from the environment. arecord copies a WAV the test made
and holds the microphone until the helper ends it; a small HTTP server of Python's own
stands in for the hub; hear_once.sh is a stub that answers with the recogniser's exit
codes. VoiceKit.js runs in Node, as the pages' functions do elsewhere.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

import pytest

from pen_hub.app import Hub
from pen_hub.config import Settings
from sim.fake_asr import FakeASR, wav_for
from tests.test_unified import ES6, UNIFIED, qml_tree, read, tappables

GAMES = UNIFIED / "games"
TOKEN = "the-token"
SQLITE = shutil.which("sqlite3") or "sqlite3"
CURL = shutil.which("curl") or "curl"
HELPERS = ["sums_once.sh", "recite_once.sh"]


# ---- the stubs

# Every stub answers nothing at all when STUB_WARM is set: the first run of a new program
# waits for the Mac's scan, so a session runs each one once before any test uses it.
WARM = '[ -n "${STUB_WARM:-}" ] && exit 0\n'

ARECORD = """#!/bin/sh
# arecord for the tests: the WAV in TAKE goes into the file named last, at once; then the
# microphone is held until the helper ends it (or five seconds pass).
echo "arecord $*" >>"$STUB_DIR/arecord.log"
[ -z "${ARECORD_FAIL:-}" ] || exit 1
for last; do :; done
cp "$TAKE" "$last"
i=0
while [ "$i" -lt 250 ] && [ ! -f "$STUB_DIR/$(basename "$last").end" ]; do
    sleep 0.02
    i=$((i + 1))
done
echo "arecord end $last" >>"$STUB_DIR/arecord.log"
"""

PS = """#!/bin/sh
# ps for the tests: an aplay is playing while $STUB_DIR/playing is there, as the pen's
# ps shows it (the eighth column is the program)
[ ! -f "$STUB_DIR/playing" ] || echo "  501 12345 12344   0 10:00PM ?? 0:00.03 aplay -q file.wav"
"""

QUIET = """#!/bin/sh
echo "$(basename "$0") $*" >>"$STUB_DIR/quiet.log"
"""

HEAR_ONCE = """#!/bin/sh
# hear_once.sh for the tests: what $HEARD_SAYS on stdout, and $HEAR_CODE as its exit code
[ -z "${HEARD_SAYS:-}" ] || printf '%s' "$HEARD_SAYS"
exit "${HEAR_CODE:-0}"
"""


class HubStub(BaseHTTPRequestHandler):
    """The hub as far as an ear can tell: /healthz and /api/pen/transcribe. What each
    answers is in `code` and `text`; a path in `code` answers with that status (0 puts the
    phone down), one not there with 200 and `text`. Every request is written down."""

    code: dict[str, int] = {}
    text: str = ""
    raw: bytes | None = None
    slow: float = 0.0
    asked: list[tuple] = []

    def log_message(self, format: str, *args: object) -> None:
        pass

    def reply(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        HubStub.asked.append(("GET", path, self.headers.get("Authorization"), b""))
        status = HubStub.code.get(path, 200)
        if status == 0:
            self.close_connection = True
            return
        self.reply(status, b'{"ok":true}' if status == 200 else b'{"error":"hub"}')

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        path = urlparse(self.path).path
        HubStub.asked.append(("POST", path, self.headers.get("Authorization"), body))
        time.sleep(HubStub.slow)
        status = HubStub.code.get(path, 200)
        if status == 0:
            self.close_connection = True
            return
        if status != 200:
            self.reply(status, b'{"error":"hub"}')
        elif HubStub.raw is not None:
            self.reply(200, HubStub.raw)
        else:
            self.reply(200, json.dumps({"ok": bool(HubStub.text), "text": HubStub.text}).encode())


@pytest.fixture(scope="session")
def stubs(tmp_path_factory) -> Path:
    """The stubs, written once and run once, in a directory of their own."""
    root = tmp_path_factory.mktemp("voice-stubs")
    for file, source in {
        "arecord": ARECORD,
        "ps": PS,
        "stop_speech.sh": QUIET,
        "radio_stop.sh": QUIET,
        "hear_once.sh": HEAR_ONCE,
    }.items():
        path = root / file
        path.write_text(source.replace("#!/bin/sh\n", "#!/bin/sh\n" + WARM, 1), encoding="utf-8")
        path.chmod(0o755)
        subprocess.run([str(path)], env={**os.environ, "STUB_WARM": "1"}, check=True, timeout=60)
    return root


@pytest.fixture
def hub():
    server = HTTPServer(("127.0.0.1", 0), HubStub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    HubStub.code, HubStub.text, HubStub.raw, HubStub.slow, HubStub.asked = {}, "", None, 0.0, []
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


class Pen:
    """A helper on this Mac: the directories it writes and the knobs of its stubs."""

    def __init__(self, tmp_path: Path, name: str, hub_url: str, stubs: Path) -> None:
        self.name = name
        self.prefix = name.removesuffix("_once.sh")
        self.helper = UNIFIED / name
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.bin = stubs
        self.knobs = tmp_path / "knobs"
        self.knobs.mkdir()
        self.work = tmp_path / "work"
        self.vw = tmp_path / "vibewand"
        self.vw.mkdir()
        self.vw.joinpath("config.json").write_text("{}", encoding="utf-8")
        self.take = tmp_path / "take.wav"
        self.take.write_bytes(wav_for("八百六十"))
        self.cloud = tmp_path / "cloud.env"
        self.cloud.write_text("", encoding="utf-8")
        self.ear = self.bin / "arkasr.so"
        self.ear.write_bytes(b"not a library: the helper only looks for the file")
        self.hub_url = hub_url
        self.env = {
            "PATH": os.defpath,
            "STUB_DIR": str(self.knobs),
            "TAKE": str(self.take),
            "WORK": str(self.work),
            "VW_DIR": str(self.vw),
            "SQLITE3": SQLITE,
            "CURL": CURL,
            "ARECORD": str(self.bin / "arecord"),
            "PS": str(self.bin / "ps"),
            "STOP_SPEECH": str(self.bin / "stop_speech.sh"),
            "RADIO_STOP": str(self.bin / "radio_stop.sh"),
            "HEAR_ONCE": str(self.bin / "hear_once.sh"),
            "PEN_HUB_CLOUD_ENV": str(self.cloud),
        }

    def at_home(self, hub: str | None = None) -> None:
        self.vw.joinpath("config.json").write_text(
            json.dumps({"api_url": hub or self.hub_url, "api_token": TOKEN}), encoding="utf-8"
        )

    def with_plan_key(self) -> None:
        self.cloud.write_text('ARK_PLAN_API_KEY="a-key-for-the-test"\n', encoding="utf-8")

    def run(self, verb: str, body: object | None = None, env: dict | None = None) -> dict:
        """One call of the helper, as the hook makes it: the body in its .in file, one
        line of JSON back; how long it took is left in `took`."""
        self.work.mkdir(exist_ok=True)
        inbox = self.work / f"{verb}.in"
        if body is None:
            inbox.unlink(missing_ok=True)
        else:
            inbox.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")
        started = time.monotonic()
        proc = subprocess.run(
            ["sh", str(self.helper), verb],
            env=self.env | (env or {}),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert proc.stderr == "", f"{verb} said on stderr: {proc.stderr}"
        assert proc.stdout.count("\n") == 1 and proc.stdout.endswith("\n"), proc.stdout
        self.took = time.monotonic() - started
        return json.loads(proc.stdout)

    def state(self) -> dict | None:
        path = self.work / f"{self.prefix}.json"
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def wait_state(self, phase: str = "done", seconds: float = 5.0) -> dict:
        """The state file once it says `phase`, as a page polls for it."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            frame = self.state()
            if frame and frame.get("phase") == phase:
                return frame
            time.sleep(0.02)
        raise AssertionError(f"no {phase} in {self.prefix}.json: {self.state()}")

    def logged(self, name: str) -> str:
        """What a stub wrote down, or "" before it wrote anything."""
        path = self.knobs / name
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    def soon(self, check, seconds: float = 3.0):
        """What `check` answers once it is not None or False; the recorder and the hearing
        the helper starts in the background take a moment to show."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            got = check()
            if got:
                return got
            time.sleep(0.02)
        raise AssertionError("it never happened")

    async def hear_from(self, text: str) -> dict:
        """One hearing with the real hub: the recorder's take says `text`, and while the
        hub hears it the event loop it lives on is left free."""
        self.take.write_bytes(wav_for(text))
        self.record()
        self.done()
        end = time.monotonic() + 5
        while time.monotonic() < end:
            frame = self.state()
            if frame and frame.get("phase") == "done":
                return frame
            await asyncio.sleep(0.02)
        raise AssertionError(f"the real hub never answered: {self.state()}")

    def alive(self, pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    def said(self, path: str) -> list[tuple]:
        return [ask for ask in HubStub.asked if ask[1] == path]

    def hear(self) -> dict:
        return self.run(f"{self.prefix}-hear")

    def record(self) -> dict:
        """The key held until the recorder is at work: hear, then the WAV is there."""
        answer = self.hear()
        self.soon(lambda: (self.work / f"{self.prefix}.wav").is_file())
        return answer

    def done(self) -> dict:
        return self.run(f"{self.prefix}-done")


@pytest.fixture(params=HELPERS)
def ear(request, tmp_path, hub, stubs) -> Pen:
    return Pen(tmp_path, request.param, hub, stubs)


# ---- the ear: sums-hear, sums-done, sums-stop and recite's


def test_hear_opens_the_microphone_at_once_and_holds_it(ear):
    assert ear.hear() == {"ok": True}

    pid = int((ear.work / f"{ear.prefix}.pid").read_text())
    log = ear.soon(lambda: ear.logged("arecord.log"))
    assert f"{ear.prefix}.wav" in log, "it records into the play's own WAV"
    assert ear.alive(pid), "arecord runs until the helper ends it"
    assert ear.state() is None, "nothing is heard until the key is let go"


def test_a_release_with_too_little_sound_is_no_speech(ear):
    ear.take.write_bytes(b"RIFF" + bytes(100))
    ear.hear()

    assert ear.done() == {"ok": False, "n": 0, "error": "no_speech"}
    assert ear.state() is None, "nothing was heard, so nothing is written"


def test_a_microphone_that_will_not_open_is_no_speech(ear):
    assert ear.hear() == {"ok": True}
    ear.run(f"{ear.prefix}-stop")
    ear.env["ARECORD_FAIL"] = "1"
    ear.hear()

    assert ear.done() == {"ok": False, "n": 0, "error": "no_speech"}


def test_done_answers_at_once_and_the_state_file_says_what_was_heard_at_home(ear):
    ear.at_home()
    HubStub.text = "八百六十\n"
    HubStub.slow = 3.0  # the hub takes its time
    ear.record()

    answer = ear.done()

    assert answer == {"ok": True, "n": 1}
    assert ear.took < 2.0, f"done waited {ear.took:.2f} s for the hub"
    assert ear.state() == {"ok": True, "n": 1, "phase": "hearing"}
    assert ear.wait_state() == {
        "ok": True,
        "n": 1,
        "phase": "done",
        "heard": "八百六十",
        "error": "",
    }
    asked = ear.said("/api/pen/transcribe")
    assert len(asked) == 1 and asked[0][2] == f"Bearer {TOKEN}"
    assert asked[0][3] == wav_for("八百六十"), "the whole WAV goes to the hub's ear"
    assert [a[1] for a in HubStub.asked if a[0] == "GET"] == ["/healthz"], "the hub is asked first"
    assert not list(ear.work.glob("*.wav")), "the recording does not stay on the pen"


def test_nothing_said_is_no_speech_and_a_hub_that_fails_is_offline(ear):
    ear.at_home()
    ear.record()
    ear.done()
    assert ear.wait_state()["error"] == "no_speech"

    HubStub.code["/api/pen/transcribe"] = 500
    ear.record()
    ear.done()
    assert ear.wait_state() == {
        "ok": False,
        "n": 2,
        "phase": "done",
        "heard": "",
        "error": "offline",
    }


def test_a_hub_that_puts_the_phone_down_is_offline(ear):
    ear.at_home()
    HubStub.code["/api/pen/transcribe"] = 0
    ear.record()
    ear.done()

    assert ear.wait_state() == {
        "ok": False,
        "n": 1,
        "phase": "done",
        "heard": "",
        "error": "offline",
    }


def test_a_hub_from_before_its_voice_routes_is_asr_unavailable(ear):
    ear.at_home()
    HubStub.code["/api/pen/transcribe"] = 404
    ear.record()

    assert ear.done() == {"ok": True, "n": 1}

    assert ear.wait_state()["error"] == "asr_unavailable"


def test_with_no_hub_and_no_plan_key_there_is_no_ear(ear):
    ear.record()

    assert ear.done() == {"ok": True, "n": 1}

    assert ear.wait_state() == {
        "ok": False,
        "n": 1,
        "phase": "done",
        "heard": "",
        "error": "asr_unavailable",
    }
    assert HubStub.asked == []


@pytest.mark.parametrize(
    "code, said, error",
    [
        (0, "疑是地上霜\n", ""),
        (4, "", "no_speech"),
        (2, "", "offline"),
        (5, "", "offline"),
        (6, "", "asr_unavailable"),
    ],
)
def test_away_from_home_the_plan_s_ear_hears_and_its_exit_code_names_what_went_wrong(
    ear, code, said, error
):
    ear.at_home(hub="http://127.0.0.1:9")  # nobody answers there
    ear.with_plan_key()
    ear.env |= {"HEARD_SAYS": said, "HEAR_CODE": str(code)}
    ear.record()

    assert ear.done() == {"ok": True, "n": 1}

    heard = ear.wait_state(seconds=3)
    assert heard["phase"] == "done" and heard["n"] == 1 and heard["error"] == error
    assert heard["heard"] == said.strip()


def test_a_second_hearing_does_not_read_the_first_one_s_result(ear):
    ear.at_home()
    HubStub.slow = 1.0
    HubStub.text = "一二三"
    ear.record()
    ear.done()

    # The first hearing is still on its way when the child tries again.
    ear.record()
    answer = ear.done()
    assert answer["n"] == 2

    HubStub.slow = 0.0
    HubStub.text = "四五六"
    assert ear.wait_state()["n"] in (1, 2)
    end = time.monotonic() + 5
    while time.monotonic() < end and ear.state()["n"] != 2:
        time.sleep(0.02)
    assert ear.state() == {"ok": True, "n": 2, "phase": "done", "heard": "四五六", "error": ""}


def test_stop_ends_the_recording_and_the_hearing(ear):
    ear.at_home()
    HubStub.slow = 3.0
    HubStub.text = "慢慢"
    ear.record()
    rec = int((ear.work / f"{ear.prefix}.pid").read_text())
    ear.done()
    hearing = int((ear.work / f"{ear.prefix}-ear.pid").read_text())
    assert not ear.alive(rec), "done ended the recording"

    assert ear.run(f"{ear.prefix}-stop") == {"ok": True}

    assert not ear.alive(hearing), "nothing of the play runs"
    assert not list(ear.work.glob("*.wav")), "the recording is gone"


def test_whatever_sounds_is_stopped_before_the_microphone_opens(ear):
    ear.hear()
    time.sleep(0.1)

    log = (ear.knobs / "quiet.log").read_text()
    assert "stop_speech.sh" in log and "radio_stop.sh" in log, (
        "the player and the speech are stopped"
    )


def test_the_microphone_waits_for_a_sound_that_was_playing(ear):
    playing = ear.knobs / "playing"
    playing.touch()
    try:
        started = time.monotonic()
        assert ear.hear() == {"ok": True}
        assert time.monotonic() - started >= 0.3, "the speaker is given its 0.3 s to let go"
    finally:
        playing.unlink()

    started = time.monotonic()
    assert ear.hear() == {"ok": True}
    assert time.monotonic() - started < 0.3, "nothing sounds: the microphone opens at once"


def test_an_unknown_verb_is_named(ear):
    assert ear.run(f"{ear.prefix}-dance") == {"ok": False, "error": "bad_kind"}


def test_hear_again_ends_the_recording_before_it(ear):
    ear.hear()
    first = int((ear.work / f"{ear.prefix}.pid").read_text())

    assert ear.hear() == {"ok": True}

    second = int((ear.work / f"{ear.prefix}.pid").read_text())
    assert second != first
    assert not ear.alive(first), "one recorder holds the one microphone"


# ---- the route of the real hub, with the helper against it


async def test_the_helpers_are_heard_by_the_real_hub_s_transcribe(tmp_path, stubs):
    settings = Settings(
        bind_host="127.0.0.1",
        tcp_port=0,
        discovery_udp_port=0,
        http_port=0,
        api_token=TOKEN,
        memos_path=str(tmp_path / "memos.jsonl"),
        lookups_path=str(tmp_path / "lookups.jsonl"),
        wordbooks_path=str(tmp_path / "wordbooks.jsonl"),
        dictation_path=str(tmp_path / "dictation.jsonl"),
    )
    hub = Hub(settings, asr=FakeASR(), agent=None)
    await hub._http.start("127.0.0.1", 0)
    try:
        for name in HELPERS:
            pen = Pen(tmp_path / name, name, hub.http_url, stubs)
            pen.at_home()
            heard = await pen.hear_from("八百六十")
            assert heard == {
                "ok": True,
                "n": 1,
                "phase": "done",
                "heard": "八百六十",
                "error": "",
            }, name
            # A take with nothing in it is no speech, as the hub's route says.
            pen.take.write_bytes(wav_for(""))
            pen.record()
            assert pen.done() == {"ok": True, "n": 2}
            end = time.monotonic() + 5
            while time.monotonic() < end and (pen.state() or {}) != {
                "ok": False,
                "n": 2,
                "phase": "done",
                "heard": "",
                "error": "no_speech",
            }:
                await asyncio.sleep(0.02)
            assert pen.state() == {
                "ok": False,
                "n": 2,
                "phase": "done",
                "heard": "",
                "error": "no_speech",
            }
    finally:
        await hub._http.stop()


# ---- the sums


@pytest.fixture
def sums(tmp_path, hub, stubs) -> Pen:
    return Pen(tmp_path, "sums_once.sh", hub, stubs)


def shape(sum: dict, grade: int) -> bool:
    """Whether a sum is one of its grade, and its answer is right."""
    q = sum["q"]
    a = sum["a"]
    if grade == 1:
        found = re.fullmatch(r"([2-9])\*([2-9])", q)
        if found:
            return int(found[1]) * int(found[2]) == a
        found = re.fullmatch(r"(\d+)/([2-9])", q)
        return (
            bool(found)
            and int(found[1]) % int(found[2]) == 0
            and int(found[1]) // int(found[2]) == a
        )
    if grade == 2:
        found = re.fullmatch(r"(1[2-9]|[2-5][0-9])\*([2-9])", q)
        return bool(found) and int(found[1]) * int(found[2]) == a
    if grade == 3:
        found = re.fullmatch(r"(\d+)([+-])(\d+)", q)
        if not found:
            return False
        x, y = int(found[1]), int(found[3])
        tens = x % 10 == 0 and y % 10 == 0 and 110 <= x <= 990
        # A sum of two stays under a thousand; a difference stays above zero.
        return tens and (
            (found[2] == "+" and 110 <= y <= 490 and x <= 490 and x + y == a)
            or (found[2] == "-" and 110 <= y < x and x - y == a)
        )
    found = re.fullmatch(r"(\d+)/([2-9])", q)
    if not found:
        return False
    return (
        int(found[1]) % int(found[2]) == 0 and 11 <= a <= 60 and int(found[1]) == a * int(found[2])
    )


@pytest.mark.parametrize("grade", [1, 2, 3, 4])
def test_a_round_is_ten_sums_of_the_grade_none_twice(sums, grade):
    # Twenty-five rounds, for the rare draws: a difference from 110 once divided by zero.
    for _ in range(25):
        answer = sums.run("sums-open", {"grade": grade})
        assert answer["ok"] is True and answer["grade"] == grade
        assert len(answer["sums"]) == 10
        assert len({s["q"] for s in answer["sums"]}) == 10, "none twice"
        assert all(shape(s, grade) for s in answer["sums"]), answer["sums"]


@pytest.mark.parametrize("body", [None, {}, {"grade": 0}, {"grade": "三"}, "not json"])
def test_a_grade_that_is_not_one_of_the_four_is_refused(sums, body):
    assert sums.run("sums-open", body) == {"ok": False, "error": "bad_grade"}


def test_without_random_bytes_no_round_is_made(sums, tmp_path):
    empty = tmp_path / "empty"
    empty.write_bytes(b"")

    assert sums.run("sums-open", {"grade": 1}, {"URANDOM": str(empty)}) == {
        "ok": False,
        "error": "no_random",
    }


# ---- VoiceKit.js, in Node

needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the kit")


def kit_function() -> str:
    """JavaScript that loads VoiceKit.js and the three data files: Kit, poems, idioms
    (every shelf), sounds (a character's own) and heard (each idiom with its sounds)."""
    names = (
        "number sayNumber saySum showSum sounds "
        "lineMatch idiomSounds idiomMatch chain shuffle books menu step"
    ).split()
    return f"""
var fs = require('fs')
var games = {json.dumps(str(GAMES))}
var src = fs.readFileSync({json.dumps(str(UNIFIED / "VoiceKit.js"))}, 'utf8')
var Kit = new Function(src.replace(/^\\.pragma library\\s*$/m, '')
    + '\\nreturn {{{", ".join(f"{name}: {name}" for name in names)}}}')()
var poems = JSON.parse(fs.readFileSync(games + '/poems.json', 'utf8')).poems
var shelves = JSON.parse(fs.readFileSync(games + '/idioms.json', 'utf8')).shelves
var idioms = [].concat.apply([], shelves.map(function(s) {{ return s.idioms }}))
var sounds = Kit.sounds(JSON.parse(fs.readFileSync(games + '/pinyin.json', 'utf8')))
var heard = Kit.idiomSounds(idioms, sounds)
function same(got, want, what) {{
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ': ' + JSON.stringify(got) + ' is not ' + JSON.stringify(want))
}}
function poem(title) {{
    for (var i = 0; i < poems.length; i++)
        if (poems[i].title === title)
            return poems[i]
    throw new Error('no ' + title)
}}
"""


def in_node(script: str) -> None:
    """Run a kit script: it passes when Node says nothing."""
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and done.stdout == "", done.stderr + done.stdout


@needs_node
def test_a_number_is_read_from_characters_from_digits_with_a_point_and_a_minus():
    in_node(
        kit_function()
        + """
same([Kit.number('二十四'), Kit.number('24'), Kit.number('俩')],
    [24, 24, 2], 'characters, digits, 俩')
same([Kit.number('二百四十'), Kit.number('两万')], [240, 20000], 'larger')
same([Kit.number('零'), Kit.number('十'), Kit.number('十一'), Kit.number('一百零五')],
    [0, 10, 11, 105], 'zeros')
same([Kit.number('一千零一十'), Kit.number('一万零五')], [1010, 10005], 'more zeros')
same([Kit.number('一百二'), Kit.number('一百二十')], [120, 120], 'a hundred and twenty')
same([Kit.number('一千二百三'), Kit.number('一千二百三十')], [1230, 1230], 'as one says it')
same([Kit.number('三点五'), Kit.number('3.5'), Kit.number('零点五')],
    [3.5, 3.5, 0.5], 'a point')
same([Kit.number('负二'), Kit.number('-3.5')], [-2, -3.5], 'a minus')
same([Kit.number('等于八百六十'), Kit.number('我算了一下，是四十八')],
    [860, 48], 'inside what was said')
same(Kit.number('二十四，不对，是三十六'), 36, 'the last word is the answer')
same([Kit.number(''), Kit.number(null), Kit.number('不知道')], [null, null, null], 'no number')
"""
    )


@needs_node
def test_every_number_the_pen_can_say_is_read_back_as_the_same_number():
    in_node(
        kit_function()
        + """
var bad = []
for (var n = 0; n <= 9999; n++) {
    if (Kit.number(Kit.sayNumber(n)) !== n)
        bad.push(n)
}
same(bad, [], 'said and heard again')
same([Kit.sayNumber(860), Kit.sayNumber(105), Kit.sayNumber(10)],
    ['八百六十', '一百零五', '十'], 'how it is said')
same([Kit.sayNumber(110), Kit.sayNumber(3.5), Kit.sayNumber(10005)],
    ['一百一十', '三点五', '一万零五'], 'with a zero in it')
same(Kit.saySum({q: '340+520', a: 860}), '三百四十，加，五百二十，等于几？', 'read: plus')
same(Kit.saySum({q: '560-380'}), '五百六十，减，三百八十，等于几？', 'read: minus')
same(Kit.saySum({q: '7*8'}), '七，乘以，八，等于几？', 'read: times')
same([Kit.saySum({q: '42/7'}), Kit.saySum({q: 'abc'})],
    ['四十二，除以，七，等于几？', ''], 'read: over; a shape it does not know')
same([Kit.showSum({q: '340+520'}), Kit.showSum({q: '560-380'}), Kit.showSum({q: 'abc'})],
    ['340 + 520 =', '560 - 380 =', ''], 'a sum as the page shows it')
same([Kit.showSum({q: '7*8'}), Kit.showSum({q: '42/7'})],
    ['7 乘 8 =', '42 除以 7 ='], 'in words the font has')
"""
    )


@needs_node
def test_a_poem_line_is_matched_by_its_sounds_with_room_for_the_microphone():
    in_node(
        kit_function()
        + """
var line = poem('咏柳').lines[0]
same(Kit.lineMatch(line, '碧玉妆成一树高', sounds), {ok: true, right: 7, of: 7}, 'said right')
// 装 for 妆 is an ear's mistake: the sounds are the same
same(Kit.lineMatch(line, '碧玉装成一树高', sounds).right, 7, "the ear's mistake")
same(Kit.lineMatch(line, '碧玉妆成树高', sounds), {ok: true, right: 6, of: 7}, 'one left out')
same(Kit.lineMatch(line, '下一句是，碧玉妆成一树高。', sounds).right, 7, 'inside a sentence')
same(Kit.lineMatch(line, '二月春风似剪刀', sounds), {ok: false, right: 0, of: 7}, 'another line')
same(Kit.lineMatch(line, '碧玉成树高', sounds), {ok: false, right: 5, of: 7}, 'two left out')
same(Kit.lineMatch(line, '', sounds).ok, false, 'nothing was heard')
var short = poem('敕勒歌').lines[1]
same(short[0], '天似穹庐', 'the line')
same(Kit.lineMatch(short, '天似穹庐', sounds), {ok: true, right: 4, of: 4}, 'four characters')
same(Kit.lineMatch(short, '天似穷庐', sounds).ok, true, 'a homophone')
same(Kit.lineMatch(short, '天似庐', sounds).ok, false, 'one of four left out')
var frost = poem('静夜思').lines[1]
same(Kit.lineMatch(frost, '疑是地上双', sounds), {ok: true, right: 5, of: 5}, '霜 heard as 双')
"""
    )


@needs_node
def test_an_idiom_is_known_by_its_sounds_and_joins_by_the_first_one():
    in_node(
        kit_function()
        + """
same(Kit.idiomMatch('意气风发', 'yi', heard, sounds),
    {ok: true, text: '意气风发', last: 'fa', known: true}, 'a known one')
same(Kit.idiomMatch('一名惊人', 'yi', heard, sounds),
    {ok: true, text: '一鸣惊人', last: 'ren', known: true}, "an ear's mistake")
same(Kit.idiomMatch('我接义不容辞', 'yi', heard, sounds),
    {ok: true, text: '义不容辞', last: 'ci', known: true}, 'a homophone')
var off = Kit.idiomMatch('三心二意', 'yi', heard, sounds)
same([off.ok, off.text, off.known], [false, '三心二意', true], 'known, but not with that sound')
same(Kit.idiomMatch('我想一想', 'yi', heard, sounds), null, 'nothing to join')
var mine = Kit.idiomMatch('医卜星相', 'yi', heard, sounds)
same([mine.ok, mine.text, mine.known], [true, '医卜星相', false], "the child's own, by its sound")
same(Kit.chain('yi', heard).length > 50, true, 'many begin with yi')
same(Kit.chain('yi', heard).every(function(x) { return x[1] === 'yi' }), true, 'all of them')
var mixed = Kit.shuffle([1, 2, 3, 4, 5, 6, 7, 8]).sort()
same(mixed, [1, 2, 3, 4, 5, 6, 7, 8], 'a copy in another order')
"""
    )


@needs_node
def test_the_poem_menu_has_the_textbook_books_and_the_seventy_five():
    in_node(
        kit_function()
        + """
var books = Kit.books(poems)
same(books.map(function(b) { return b.name }),
    ['一上', '一下', '二上', '二下', '三上', '三下', '四上', '四下', '必背 75 首'], 'the books')
same(books[books.length - 1].ids.length, 75, 'the seventy-five')
same(poem('静夜思').book.split(' ').sort(), ['kb17', '一下'], 'in two books')
same([Kit.menu(0, 4).rows, Kit.menu(1, 4).rows, Kit.menu(2, 4).rows, Kit.menu(3, 4).rows],
    [[0, 1, 2], [0, 1, 2], [1, 2, 3], [1, 2, 3]], 'three rows; the window stops at the ends')
same([Kit.menu(0, 2).rows, Kit.menu(1, 2).rows, Kit.menu(0, 1).rows, Kit.menu(0, 0)],
    [[0, 1, -1], [0, 1, -1], [-1, 0, -1], {rows: [-1, -1, -1], place: '0/0', more: false}],
    'a short list: -1 where it has no row')
same([Kit.menu(1, 31).place, Kit.menu(30, 31).place, Kit.menu(0, 31).more, Kit.menu(29, 31).more],
    ['2/31', '31/31', true, false], 'the place and whether more follow')
same([Kit.step(0, -1, 4), Kit.step(3, 1, 4), Kit.step(1, 1, 4)], [3, 0, 2], 'it wraps')
"""
    )


# ---- the data files


def test_the_data_files_are_whole_and_small():
    for name in ("poems.json", "idioms.json", "pinyin.json"):
        assert (GAMES / name).stat().st_size < 48 * 1024, name
    poems = json.loads((GAMES / "poems.json").read_text(encoding="utf-8"))
    sounds = json.loads((GAMES / "pinyin.json").read_text(encoding="utf-8"))["sounds"]
    said = {ch: sound for sound, chars in sounds.items() for ch in chars}

    numbers = sorted(
        int(tag[2:])
        for poem in poems["poems"]
        for tag in poem["book"].split()
        if tag.startswith("kb")
    )
    assert numbers == list(range(1, 76)), "the seventy-five of the appendix, each once"
    assert len(poems["poems"]) == 90
    for poem in poems["poems"]:
        assert set(poem) == {"title", "author", "book", "source", "lines"}, poem["title"]
        assert poem["source"] and poem["lines"], poem["title"]
        for text, pinyin in poem["lines"]:
            chars = [ch for ch in text if "\u3400" <= ch <= "\u9fff"]
            assert pinyin.split() == [said[ch] for ch in chars], (poem["title"], text)
            assert not text.endswith(("，", "。", "？", "！", "；")), text

    idioms = json.loads((GAMES / "idioms.json").read_text(encoding="utf-8"))
    flat = [idiom for shelf in idioms["shelves"] for idiom in shelf["idioms"]]
    assert [shelf["name"] for shelf in idioms["shelves"]] == ["常用", "较常用", "更多"]
    assert len(flat) == 1339 and len({i[0] for i in flat}) == 1339
    for word, first, last in flat:
        assert re.fullmatch(r"[\u4e00-\u9fff]{4}", word), word
        assert re.fullmatch(r"[a-z]{1,6}", first) and re.fullmatch(r"[a-z]{1,6}", last), word
    # The first and last are read from the whole idiom, not a character alone.
    assert [idiom for idiom in flat if idiom[0] == "一目十行"] == [["一目十行", "yi", "hang"]]
    assert [idiom for idiom in flat if idiom[0] == "拔苗助长"] == [["拔苗助长", "ba", "zhang"]]


def test_the_bake_is_what_is_on_disk():
    pytest.importorskip("pypinyin", reason="needs pypinyin: uv run --with pypinyin")
    done = subprocess.run(
        [sys.executable, str(UNIFIED.parent / "scripts/bake_poems.py"), "--check"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr


# ---- the dispatcher


def test_the_dispatcher_names_the_helpers_in_order():
    lines = read("pen_cmd.sh").splitlines()
    mine = [line for line in lines if re.match(r"\s+(cards|recite|sums)-\*\)", line)]
    assert mine == [
        '    cards-*) exec "$UNIFIED/dict_once.sh" "$verb" ;;',
        '    recite-*) exec "$UNIFIED/recite_once.sh" "$verb" ;;',
        '    sums-*) exec "$UNIFIED/sums_once.sh" "$verb" ;;',
    ]
    # … and stand in alphabetical order among the one-line cases
    prefixes = [m[1] for m in re.finditer(r"^\s+(\S+\*)\) exec ", read("pen_cmd.sh"), re.M)]
    assert prefixes == sorted(prefixes), prefixes


def test_every_verb_the_helpers_answer_is_a_word_the_hook_takes():
    for name in HELPERS:
        verbs = re.findall(r"^\s{4}(\w+-\w+)\)", read(name), re.M)
        assert verbs, name
        for verb in verbs:
            assert re.fullmatch(r"[a-z0-9-]{1,23}", verb), verb


def test_the_kit_is_javascript_5():
    assert not ES6.search(read("VoiceKit.js"))


def test_the_helpers_are_posix_shell():
    shells = ["sh"] + (["dash"] if shutil.which("dash") else [])
    for name in HELPERS:
        source = read(name)
        for shell in shells:
            subprocess.run([shell, "-n", str(UNIFIED / name)], check=True)
        assert not re.search(r"\blocal\b|\$'|\bdeclare\b|\barray=", source), name
        assert "$RANDOM" not in source, f"{name}: busybox ash is not known to have it"


# ---- the word cards' verb: cards-book in dict_once.sh

BOOK = "wb-0123456789ab"


@pytest.fixture
def dictation(tmp_path) -> dict:
    """A generation of the dictation directory as a sync leaves it, written by hand: the
    dictionary's answers for five folds, and a word book of 55 words, five of which the
    dictionary knows. The environment the helper runs with."""
    root = tmp_path / "dictation"
    gen = root / "gen" / "1"
    (gen / "books").mkdir(parents=True)
    (root / "CURRENT").write_text("1\n", encoding="utf-8")
    (gen / "words.tsv").write_text("", encoding="utf-8")
    (gen / "local.tsv").write_text("", encoding="utf-8")
    (gen / "dict.tsv").write_text(
        "apple\tapple\t\t苹果；苹果树\tapple\n"
        "ice cream\tice cream\t\t冰淇淋\tice cream\n"
        "lion\tlion\t大象\t\tlion\n"
        "put\tput\t\t放，放置；put v.&n.\tput\n",
        encoding="utf-8",
    )
    (gen / "books.tsv").write_text(
        f"{BOOK}\t四年级上\t2026-12-16T13:41:12+00:00\t55\nwb-000000000002\t已删\t2026-12-16\t1\n",
        encoding="utf-8",
    )
    words = ["Apple\t苹果", "ice cream\t", "lion\t", "monkey\t", "put\t"]
    words += [f"word{n}\t" for n in range(50)]
    (gen / "books" / f"{BOOK}.tsv").write_text("\n".join(words) + "\n", encoding="utf-8")
    flock = shutil.which("flock")
    if not flock:  # the flock of tests/conftest.py's fixture, made here the same way
        flock = str(tmp_path / "flock")
        Path(flock).write_text(
            f"#!{sys.executable}\n"
            "import fcntl, sys\n"
            "fcntl.flock(int(sys.argv[-1]), fcntl.LOCK_EX)\n",
            encoding="utf-8",
        )
        Path(flock).chmod(0o755)
    return {
        "PATH": os.defpath,
        "WORK": str(tmp_path / "work"),
        "DICT_DIR": str(root),
        "VW_DIR": str(tmp_path / "vibewand"),
        "STOCK_DB": str(tmp_path / "none-DATA.db"),
        "FACTORY_DICT": str(tmp_path / "none-dict.db"),
        "SQLITE3": SQLITE,
        "FLOCK": flock,
        "PEN_HUB_CLOUD_ENV": str(tmp_path / "no-cloud.env"),
    }


def cards(dictation: dict, body: object | None) -> dict:
    """One call of cards-book, as the hook makes it."""
    work = Path(dictation["WORK"])
    work.mkdir(exist_ok=True)
    inbox = work / "cards-book.in"
    if body is None:
        inbox.unlink(missing_ok=True)
    else:
        inbox.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")
    proc = subprocess.run(
        ["sh", str(UNIFIED / "dict_once.sh"), "cards-book"],
        env=dictation,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.stderr == "" and proc.stdout.endswith("\n"), proc.stderr
    assert len(proc.stdout.encode()) < 8192, "what the hook can answer whole"
    return json.loads(proc.stdout)


def test_a_word_book_comes_fifty_words_at_a_time_with_the_chinese_dictation_reads(dictation):
    first = cards(dictation, {"id": BOOK})

    assert first["ok"] is True and (first["id"], first["name"], first["count"], first["next"]) == (
        BOOK,
        "四年级上",
        55,
        50,
    )
    assert first["words"][:5] == [
        {"text": "Apple", "zh": "苹果"},  # the parent's meaning, the book's own spelling
        {"text": "ice cream", "zh": "冰淇淋"},  # the dictionary's first sense
        {"text": "lion", "zh": "大象"},  # its short meaning
        {"text": "monkey", "zh": ""},  # a word the dictionary does not have
        {"text": "put", "zh": "放"},  # the first sense, cut where its list begins
    ]
    assert first["words"][5:] == [{"text": f"word{n}", "zh": ""} for n in range(45)]

    rest = cards(dictation, {"id": BOOK, "at": 50})
    assert (rest["count"], rest["next"]) == (55, None)
    assert rest["words"] == [{"text": f"word{n}", "zh": ""} for n in range(45, 50)]

    beyond = cards(dictation, {"id": BOOK, "at": 60})
    assert beyond["words"] == [] and beyond["next"] is None


def test_the_word_cards_write_nothing(dictation):
    cards(dictation, {"id": BOOK})

    root = Path(dictation["DICT_DIR"])
    assert not (root / "session.json").exists() and not (root / "prefs.json").exists()
    assert not (root / "results.jsonl").exists(), "no mark, no round: only read"


@pytest.mark.parametrize(
    "body, error",
    [
        (None, "no_body"),
        ({}, "no_body"),
        ({"id": "../etc"}, "no_book"),
        ({"id": "wb-000000000000"}, "no_book"),  # well formed, and not on the pen
        ({"id": "wb-000000000002"}, "no_book"),  # in the index, its file gone
        ({"id": BOOK, "at": "many"}, "no_body"),
        ("not json", "no_body"),
    ],
)
def test_a_word_book_that_is_not_one_is_named(dictation, body, error):
    answer = cards(dictation, body)

    assert answer["ok"] is False and answer["error"] == error
    assert answer["frame"] is None, "an error carries the frame of the round in place, or null"


# ---- the pages

from tests.test_dictation_pen_pages import box, own  # noqa: E402

PAGES = ["MentalSumsPage.qml", "WordCardsPage.qml", "PoemChainPage.qml", "IdiomChainPage.qml"]
STOP_OF = {
    "MentalSumsPage.qml": "sums",
    "PoemChainPage.qml": "recite",
    "IdiomChainPage.qml": "recite",
}


@pytest.mark.parametrize("name", PAGES)
def test_the_qml_of_the_pages_is_javascript_5(name):
    assert not ES6.search(read(name)), name


@pytest.mark.parametrize("name", PAGES)
def test_the_back_key_is_56_by_44_and_the_page_is_the_screen(name):
    source = read(name)
    assert box(own(source, "MouseArea", "backArea")) == (0, 0, 56, 44)
    assert "width: AppTheme.currentTheme.var_screen_width" in source
    assert "property bool hideStockStatusBar: true" in source
    assert re.search(r'property bool slidePopEnabled: .*page\.view === "menu"', source), (
        "a finger that drifts must not leave a round"
    )


@pytest.mark.parametrize("name", PAGES)
def test_no_word_is_under_twelve_pixels_and_every_thing_tapped_is_44_high(name):
    source = read(name)
    sizes = [int(n) for n in re.findall(r"font\.pixelSize:\s*(\d+)", source)]
    assert sizes and min(sizes) >= 12, sizes
    # The one line of 12 is the muted line under a menu row, which nobody taps.
    assert source.count("font.pixelSize: 12") == 1
    assert re.search(r"font\.pixelSize: 12\n\s+color: row\.on \? \"#ffe9ad\" : \"#8b94c8\"", source)
    assert re.search(
        r"text: row\.entry\.name\n\s+font\.pixelSize: 16\n\s+font\.bold: true", source
    ), "a row's name is 16 and bold"
    for head, height in tappables(source, qml_tree(source)[0]):
        assert height is not None and height >= 44, f"{head}: 44 px or more high"


@pytest.mark.parametrize("name", PAGES)
def test_the_menu_has_three_rows_44_high_and_the_framed_one_gold(name):
    source = read(name)
    assert "model: 3" in own(source, "Repeater")
    row = own(source, "delegate: Rectangle")
    assert box(row)[2:] == (304, 44) and re.search(r"^\s*y:\s*44 \* index\s*$", row, re.M)
    assert 'border.color: on ? "#ffd35e" : "#3f4882"' in row
    assert "Voice.menu(page.framed, page.items.length)" in source
    assert "return page.window.place" in own(source, "function headerRight"), "the place is said"


@pytest.mark.parametrize("name", PAGES)
def test_the_screen_stays_lit_for_a_round_and_the_page_cleans_up_when_left(name):
    source = read(name)
    assert "devManager.setScrBrightTimeTimerEnabled(!on)" in own(source, "function setLit")
    destruction = own(source, "Component.onDestruction:")
    assert "ttsManager.stop()" in destruction and "setLit(false)" in destruction
    if name in STOP_OF:
        assert f'Kit.post("{STOP_OF[name]}-stop", "", function()' in destruction, name
        assert f'Kit.post("{STOP_OF[name]}-stop", "", function()' in own(
            source, "function leaveRound"
        )
    assert not re.search(r"^\s*running:\s*true\s*$", source, re.M), "nothing runs at rest"
    say = own(source, "function say")
    assert say.index("ttsManager.stop()") < say.index("ttsManager.play("), (
        "never over another sound"
    )


def test_the_cards_score_is_made_new_by_every_grade():
    """A map or a list changed in place tells no binding (seen in a render on 2026-12-17:
    the score stayed at zero while the round went on). Every grade moves `marked`, and
    whatever the screen binds to reads it first."""
    source = read("WordCardsPage.qml")
    assert "page.marked += 1" in own(source, "function grade")
    assert "page.marked = 0" in own(source, "function begin")
    for name in ("headerRight", "missed", "scoreLine", "missedLine"):
        assert re.match(r"\n\s+(var graded = )?page\.marked\n", own(source, f"function {name}")), (
            name
        )


def test_every_verb_the_pages_name_is_one_a_helper_answers():
    answered = {
        name: set(re.findall(r"^\s{4}(\w+-\w+)\)", read(f"{name}_once.sh"), re.M))
        for name in ("sums", "recite", "dict")
    }
    for name in PAGES:
        named = set(re.findall(r'Kit\.post\("([a-z-]+)"', read(name)))
        assert named, name
        for verb in named:
            helper = "dict" if verb in ("dict-sources", "cards-book") else verb.split("-")[0]
            assert verb in answered[helper], (name, verb)


# ---- the pages' functions, run outside QML

# The pen as the pages use it: the hook's door (every call is answered by the reply
# queued for it), the speaker, the screen's switch, a page stack, the files beside the
# page read as Qt reads them, and VoiceKit itself.
HARNESS = f"""
function same(got, want, what) {{
    if (JSON.stringify(got) !== JSON.stringify(want))
        throw new Error(what + ': ' + JSON.stringify(got) + ' is not ' + JSON.stringify(want))
}}
var posted = []
var stack = []
var replies = []
var PenSettings = {{pageStack: {{
    push: function(page) {{ stack.push(String(page)) }},
    pop: function() {{ stack.push('pop') }} }} }}
var files = {{
    'games/poems.json': {json.dumps((GAMES / "poems.json").read_text(encoding="utf-8"))},
    'games/idioms.json': {json.dumps((GAMES / "idioms.json").read_text(encoding="utf-8"))},
    'games/pinyin.json': {json.dumps((GAMES / "pinyin.json").read_text(encoding="utf-8"))}}}
var Qt = {{resolvedUrl: function(url) {{ return url }}}}
function XMLHttpRequest() {{
    var self = this
    this.open = function(method, url) {{ self.url = url }}
    this.send = function() {{
        self.readyState = 4
        self.responseText = files[self.url]
        self.onreadystatechange()
    }}
}}
XMLHttpRequest.DONE = 4
var Kit = {{
    post: function(verb, body, onDone) {{
        posted.push([verb, body])
        if (replies.length)
            replies.shift()(verb, body, onDone)
        else
            onDone(0, null)
    }},
    readState: function(name, onFrame, onMissing) {{
        posted.push(['state:' + name])
        if (replies.length)
            replies.shift()(name, onFrame, onMissing)
        else
            onMissing()
    }} }}
function clock() {{
    var c = {{restarts: 0, stops: 0, onTriggered: null}}
    c.restart = function() {{ c.restarts++ }}
    c.stop = function() {{ c.stops++ }}
    c.fire = function() {{ c.onTriggered() }}
    return c
}}
var tts = []
var ttsManager = {{
    stop: function() {{ tts.push('stop') }},
    play: function(text, lang) {{ tts.push([text, lang]) }} }}
var lit = []
var devManager = {{setScrBrightTimeTimerEnabled: function(on) {{ lit.push(on) }} }}
function answered(status, data) {{
    return function(verb, body, onDone) {{ onDone(status, data) }}
}}
function frame(n, heard, error) {{
    return function(name, onFrame) {{
        onFrame({{ok: !error, n: n, phase: 'done', heard: heard, error: error || ''}})
    }}
}}
var Voice = new Function(require('fs').readFileSync({str(UNIFIED / "VoiceKit.js")!r}, 'utf8')
    .replace(/^\\.pragma library\\s*$/m, '')
    + '\\nreturn {{menu: menu, step: step, number: number, sayNumber: sayNumber, saySum: saySum,'
    + ' showSum: showSum, lineMatch: lineMatch, idiomSounds: idiomSounds, idiomMatch: idiomMatch,'
    + ' chain: chain, shuffle: shuffle, sounds: sounds, books: books}}')()
// A page as QML declares it: its properties, and window as a binding on them.
function pageOf(state) {{
    Object.defineProperty(state, 'window', {{
        get: function() {{ return Voice.menu(state.framed, state.items.length) }} }})
    return state
}}
// heardBy <page> <text> [error]: 音量减 held, the microphone open, let go, the state read.
function heardBy(page, text, error) {{
    var n = page.waiting + 1
    replies.push(answered(200, {{ok: true}}))
    page.keyHeld('down')
    same(page.mic, true, 'the microphone is open')
    replies.push(answered(200, {{ok: true, n: n}}))
    page.keyReleased('down')
    replies.push(frame(n, text, error))
    page.poll()
}}
"""


def functions(name: str, on: str) -> str:
    """The functions of a page as JavaScript 5 text, each put on `on`, the page's own
    object as the harness has it."""
    found = list(re.finditer(r"\n    function (\w+)\([^)]*\) \{.*?\n    \}\n", read(name), re.S))
    assert found, name
    return "".join(f.group(0) for f in found) + "".join(
        f"\n{on}.{f.group(1)} = {f.group(1)}" for f in found
    )


@needs_node
def test_sums_a_round_ten_sums_and_the_wrong_ones_again():
    in_node(
        HARNESS
        + """
var ear = clock(), next = clock(), noticeTimer = clock()
next.onTriggered = function() { page.goOn() }
var page = pageOf({view: 'menu', items: [], framed: 0, grade: 0, sums: [], pos: 0, good: 0, bad: 0,
    again: [], stillWrong: [], second: false, verdict: '', answer: '', notice: '',
    listening: false, mic: false, waiting: -1, polls: 0, held: {down: false, up: false}, lit: false,
    grades: [{name: '表内乘除'}, {name: '两位数乘一位数'}, {name: '几百几十加减'},
             {name: '除数是一位数的除法'}]})
Object.defineProperty(page, 'sum', {
    get: function() { return page.sums[page.pos] || {q: '', a: 0} }})
"""
        + functions("MentalSumsPage.qml", "page")
        + """
page.showMenu()
same([page.view, page.items.length, page.window.rows, page.window.more],
    ['menu', 4, [0, 1, 2], true], 'four grades')
page.keyTapped('up'); page.keyTapped('up')
same([page.framed, page.window.rows, page.window.more], [2, [1, 2, 3], false], 'a tap of 音量加')
page.keyTapped('down')
same(page.framed, 1, 'a tap of 音量减')
page.keyTapped('down'); page.keyTapped('down')
same(page.framed, 3, 'at the start it wraps to the end')
// A hold of either key begins the framed grade; ten sums come from the pen.
var ten = []
for (var n = 0; n < 10; n++)
    ten.push({q: (12 + n) + '*3', a: (12 + n) * 3})
replies.push(answered(200, {ok: true, grade: 4, sums: ten}))
page.keyHeld('up'); page.keyReleased('up')
same([page.view, page.grade, page.pos, posted.slice(-1)[0][0]], ['ask', 3, 0, 'sums-open'], 'begun')
// The helper numbers the grades from 1.
same(JSON.parse(posted.slice(-1)[0][1]), {grade: 4}, 'the grade asked for')
var SUM12 = '十二，乘以，三，等于几？'
same([tts.slice(-2), lit.slice(-1)], [['stop', [SUM12, 'zh-CN']], [false]], 'read')
same([page.statusLine(), page.headerRight()], ['', '1 / 10'], 'nothing else to say')
// 音量减 held opens the microphone; the page says it listens once it is open.
replies.push(answered(200, {ok: true})); page.keyHeld('down')
same([page.listening, page.mic, page.statusLine()], [true, true, '正在听，请说…'], 'listening')
page.keyTapped('up')
same(tts.slice(-1), [['十二，乘以，三，等于几？', 'zh-CN']], 'a tap reads the sum again')
replies.push(answered(200, {ok: true, n: 1})); page.keyReleased('down')
same([page.listening, page.waiting, ear.restarts], [false, 1, 1], 'let go: the hearing is awaited')
same(page.statusLine(), '等一等…', 'waiting for the ear')
replies.push(frame(1, '三十六', '')); page.poll()
same([page.view, page.verdict, page.answer, page.good],
    ['said', '对了', '12 乘 3 = 36', 1], 'characters')
same(tts.slice(-1), [['对了', 'zh-CN']], 'the pen says 对了')
next.fire()
var SUM13 = '十三，乘以，三，等于几？'
same([page.view, page.pos, tts.slice(-1)[0][0]], ['ask', 1, SUM13], 'the next sum')
heardBy(page, '答案是三十九。', '')
same([page.verdict, page.good], ['对了', 2], 'characters inside a sentence')
next.fire()
// A wrong one: the pen says the right one, and the sum comes back at the end.
heardBy(page, '一百', '')
same([page.verdict, page.bad, page.again.length], ['不对', 1, 1], 'wrong')
same(tts.slice(-1), [['不对，是四十二', 'zh-CN']], 'and the right one')
page.keyTapped('up')
same([page.view, page.pos], ['ask', 3], 'a tap in the verdict goes on at once')
// Nothing was heard, or there is no ear: the sum stays and can be answered again.
heardBy(page, '', 'no_speech')
same([page.view, page.pos, tts.slice(-1)[0][0]], ['ask', 3, '没有听清，请再说一次'], 'no speech')
heardBy(page, '', 'asr_unavailable')
same(tts.slice(-1)[0][0], '没有听到，回家再试', 'no ear')
heardBy(page, '', 'offline')
same(tts.slice(-1)[0][0], '连不上家里服务器', 'offline')
// A hold of 音量减 that opened nothing says so.
replies.push(answered(0, null))
page.keyHeld('down')
page.keyReleased('down')
same([page.listening, tts.slice(-1)[0][0]], [false, '麦克风没有打开，再试一次'], 'no microphone')
// The rest in digits, then in characters.
for (var i = 3; i < 10; i++) {
    heardBy(page, i === 3 ? '45' : '' + ((12 + i) * 3), '')
    page.nextAtOnce()
}
same([page.view, page.second, page.pos, page.sums.length],
    ['ask', true, 0, 1], 'the wrong ones again')
heardBy(page, '四十二', '')
page.nextAtOnce()
var SCORE = '对了 10 个，错了 1 个'
same([page.view, page.scoreLine(), page.headerRight()], ['done', SCORE, '1/2'], 'done')
same(lit.slice(-1), [true], "the screen's timer runs again")
same(tts.slice(-1), [[SCORE, 'zh-CN']], 'the score is said')
// 再来一轮 asks the pen for new sums of the same grade; 回到词书 is the menu.
replies.push(answered(200, {ok: true, grade: 4, sums: ten}))
page.keyHeld('down'); page.keyReleased('down')
same([page.view, page.pos, page.second], ['ask', 0, false], 'a new round')
// Both keys held goes back, and the round's stop verb is sent.
page.keyHeld('up'); page.keyHeld('down'); page.keyReleased('up'); page.keyReleased('down')
same([page.view, posted.slice(-1)[0][0], lit.slice(-1), tts.slice(-1)[0]],
    ['menu', 'sums-stop', [true], 'stop'], 'back, and stopped')
page.goBack()
same(stack.slice(-1), ['pop'], 'back from the menu leaves')
"""
    )


@needs_node
def test_cards_show_the_chinese_then_a_key_grades_and_a_missed_word_comes_back():
    in_node(
        HARNESS
        + """
var arm = clock(), noticeTimer = clock()
arm.onTriggered = function() { page.armed = true }
var page = pageOf({view: 'menu', items: [], framed: 0, books: [], book: -1, words: [], queue: [],
    marks: {}, card: {text: '', zh: ''}, armed: false, notice: '', roundSize: 20,
    held: {down: false, up: false}, lit: false})
// The book's words in their order: what is shuffled on the pen is fixed here.
Voice.shuffle = function(list) { return list.slice() }
"""
        + functions("WordCardsPage.qml", "page")
        + """
page.items = []
replies.push(answered(200, {ok: true, books: [
    {id: 'wb-000000000001', name: '四年级上', count: 3},
    {id: 'wb-000000000002', name: '常用词', count: 2}]}))
page.loadBooks()
same([page.view, page.items.map(function(x) { return x.name + ' ' + x.note }), page.headerRight()],
    ['menu', ['四年级上 3 个词', '常用词 2 个词'], '1/2'], 'the word books of 听写')
page.keyTapped('down')
same([page.framed, page.window.rows], [1, [0, 1, -1]], 'wraps to the last')
// A hold begins the book: its words come a page at a time, and are shuffled.
var words = [{text: 'elephant', zh: '大象'},
    {text: 'ice cream', zh: '冰淇淋'}, {text: 'monkey', zh: ''}]
var BOOK2 = {ok: true, id: 'wb-000000000002', name: '常用词', count: 3}
replies.push(answered(200, Object.assign({}, BOOK2, {next: 1, words: words.slice(0, 1)})))
replies.push(answered(200, Object.assign({}, BOOK2, {next: null, words: words.slice(1)})))
page.keyHeld('down'); page.keyReleased('down')
same([page.view, page.words.length, page.queue.length, page.book],
    ['ask', 3, 3, 1], 'a round of the book\\u2019s words')
same([posted.slice(-1)[0][1], lit.slice(-1)[0]],
    ['{"id":"wb-000000000002","at":1}', false], 'two pages')
same(tts.slice(-1), [[page.card.text, 'en-US']], 'the word is said in English')
// A tap shows and says the Chinese; the press that showed it does not grade it.
var shown = page.card.text
page.keyTapped('up')
same([page.view, page.armed], ['grade', false], 'shown, not yet gradeable')
page.keyTapped('down')
same(page.view, 'grade', 'too soon: nothing is graded')
arm.fire()
same(page.armed, true, 'a moment later a key counts')
same(tts.slice(-1)[0], ['大象', 'zh-CN'], 'the meaning is said')
// 没记住: the word goes to the end of the queue and comes back in the same round.
var missed = shown
page.keyTapped('down')
same([page.view, page.marks[missed], page.queue.length], ['ask', false, 3], 'back of the queue')
// 会了 the other two, then the missed one again, 会了 this time.
for (var i = 0; i < 2; i++) {
    page.keyTapped('up'); arm.fire(); page.keyTapped('up')
}
same([page.view, page.card.text, page.headerRight()], ['ask', missed, '3 / 4'], 'it comes back')
page.keyTapped('up'); arm.fire(); page.keyTapped('up')
// The score counts every word by its last mark: the one that came back is known now.
same([page.view, page.scoreLine(), page.missedLine(), page.headerRight()],
    ['done', '会了 3 个，没记住 0 个', '全都记住了', '1/2'], 'the score, and what to look at')
same(lit.slice(-1), [true], "the screen's timer runs again")
// 再来一轮: the same book, in another order.
replies.push(answered(200, {ok: true, id: 'wb-000000000002', name: '常用词', count: 3, next: null,
    words: words}))
page.keyHeld('up'); page.keyReleased('up')
same([page.view, page.queue.length, page.marks, page.second === undefined],
    ['ask', 3, {}, true], 'again')
// The word with no Chinese is still graded; a 没记住 word is offered once more at the end.
for (var i = 0; i < 6 && page.view !== 'done'; i++) {
    page.keyTapped('up'); arm.fire()
    var known = page.card.zh !== ''
    page.keyTapped(known ? 'up' : 'down')
}
same([page.view, page.scoreLine(), page.items[0].name],
    ['done', '会了 2 个，没记住 1 个', '没记住的再来一遍'], 'learnt')
// Back goes to the books; back from there leaves the page. Nothing runs on the pen.
page.goBack()
same([page.view, page.framed, page.headerRight()], ['menu', 1, '2/2'], 'the books again')
same(posted.filter(function(p) { return p[0].indexOf('stop') >= 0 }), [], 'no stop verb')
page.goBack()
same(stack.slice(-1), ['pop'], 'leaves')
"""
    )


@needs_node
def test_poems_the_title_then_each_line_joined_by_its_sounds():
    in_node(
        HARNESS
        + """
var ear = clock(), next = clock(), noticeTimer = clock()
next.onTriggered = function() { page.goOn() }
var page = pageOf({view: 'menu', level: 1, items: [], framed: 0, poems: [], books: [], sounds: {},
    book: -1, poem: {title: '', author: '', lines: []}, at: 0, good: 0, missed: 0, given: false,
    verdict: '', answer: '', notice: '', listening: false, mic: false, waiting: -1, polls: 0,
    held: {down: false, up: false}, lit: false})
"""
        + functions("PoemChainPage.qml", "page")
        + """
page.load()
var BOOKS = ['一上', '一下', '二上', '二下', '三上', '三下', '四上', '四下', '必背 75 首']
same([page.view, page.items.map(function(x) { return x.name }), page.window.more],
    ['menu', BOOKS, true], 'the books')
page.keyTapped('down')
same(page.framed, 8, 'wraps to the last book')
page.keyTapped('down'); page.keyTapped('down'); page.keyTapped('down'); page.keyTapped('down')
same([page.framed, page.headerTitle()], [4, '古诗接句'], 'a tap of 音量减')
// A hold opens the book framed: its poems, by title and first line.
page.keyHeld('up'); page.keyReleased('up')
same([page.view, page.level, page.book, page.headerTitle()],
    ['menu', 2, 4, '古诗 · 三上'], 'the book')
var where = page.items.map(function(x) { return x.name }).indexOf('山行')
same(page.items[where].note, '杜牧 · 远上寒山石径斜', 'who wrote it, and the first line')
page.framed = where
page.keyHeld('up'); page.keyReleased('up')
same([page.view, page.at, page.poem.title, page.cueText(), page.headerRight()],
    ['ask', 0, '山行', '《山行》', '1 / 4'], 'the title is the first cue')
same([tts.slice(-1), lit.slice(-1)[0]], [[['《山行》，杜牧。', 'zh-CN']], false], 'read')
// The next line, said right but heard with an ear\\u2019s mistake.
heardBy(page, '远上寒山石径协', '')
same([page.view, page.verdict, page.good, page.answer, page.missed],
    ['said', '接上了', 1, '', 0], 'joined')
next.fire()
same([page.view, page.at, page.cueText(), tts.slice(-1)[0][0]],
    ['ask', 1, '远上寒山石径斜', '远上寒山石径斜。'], 'the line said is the cue now')
// One that does not match: the right one is given, and it is the next cue, not read again.
heardBy(page, '不知道', '')
same([page.verdict, page.answer, page.missed, tts.slice(-1)[0][0]],
    ['下一句是', '白云生处有人家', 1, '下一句是，白云生处有人家'], 'given')
next.fire()
same([page.view, page.at, page.cueText(), tts.slice(-1)[0][0]],
    ['ask', 2, '白云生处有人家', '下一句是，白云生处有人家'], 'not read again')
// A tap reads it again; a hold of 音量加 gives the line.
page.keyTapped('down')
same(tts.slice(-1)[0][0], '白云生处有人家。', '再读一遍')
page.keyHeld('up'); page.keyReleased('up')
same([page.verdict, page.answer, page.missed], ['下一句是', '停车坐爱枫林晚', 2], 'given by a hold')
next.fire()
heardBy(page, '霜叶红于二月花', '')
next.fire()
var SCORE2 = '接上了 2 句，没接上 2 句'
var ENDS = ['再背一遍', '换一首']
var NAMES = page.items.map(function(x) { return x.name })
same([page.view, page.scoreLine(), NAMES, page.headerRight()], ['done', SCORE2, ENDS, '1/2'], 'end')
same(lit.slice(-1), [true], "the screen's timer runs again")
// Back from the end goes to the book; back again to the books; then out.
page.keyHeld('up'); page.keyHeld('down'); page.keyReleased('up'); page.keyReleased('down')
same([page.view, page.level, posted.slice(-1)[0][0]],
    ['menu', 2, 'recite-stop'], 'back, and stopped')
page.goBack()
same([page.view, page.level], ['menu', 1], 'the books')
page.goBack()
same(stack.slice(-1), ['pop'], 'leaves')
"""
    )


@needs_node
def test_idioms_are_joined_by_the_last_sound_and_one_is_given_after_ten_seconds():
    in_node(
        HARNESS
        + """
var ear = clock(), next = clock(), wait = clock(), noticeTimer = clock()
next.onTriggered = function() { page.goOn() }
wait.onTriggered = function() { page.give() }
var page = pageOf({view: 'menu', items: [], framed: 0, shelves: [], all: [], prepared: [],
    sounds: {}, shelf: 0, current: ['', '', ''], score: 0, cueSaid: false, verdict: '', answer: '',
    notice: '', listening: false, mic: false, waiting: -1, polls: 0,
    held: {down: false, up: false}, lit: false})
"""
        + functions("IdiomChainPage.qml", "page")
        + """
page.load()
same([page.view, page.items.map(function(x) { return x.name + ' ' + x.note }), page.headerRight()],
    ['menu', ['常用 439 个成语', '较常用 450 个成语', '更多 450 个成语'], '1/3'], 'three shelves')
page.keyTapped('down')
same([page.framed, page.window.rows, page.headerRight()], [2, [0, 1, 2], '3/3'], 'the last shelf')
// A hold begins the shelf framed.
page.keyHeld('up'); page.keyReleased('up')
same([page.view, page.shelf, page.waiting < 0, wait.restarts, lit.slice(-1)[0]],
    ['ask', 2, true, 1, false], 'the chain begins on 更多')
same(tts.slice(-1), [[page.current[0], 'zh-CN']], 'the idiom is said')
same(page.all.some(function(x) { return x[0] === page.current[0] }), true, 'one of the idioms')
// A known idiom by its sounds, with an ear\\u2019s mistake, joins by the last sound.
page.current = ['一心一意', 'yi', 'yi']
heardBy(page, '一名惊人', '')
same([page.verdict, page.answer, page.score, page.current, page.headerRight()],
    ['接上了', '一鸣惊人', 1, ['一鸣惊人', 'yi', 'ren'], '接上 1 个'], 'joined')
same(tts.slice(-1), [['接上了，一鸣惊人', 'zh-CN']], 'said and read')
next.fire()
same([page.view, page.cueSaid, tts.slice(-1)[0][0]],
    ['ask', false, '接上了，一鸣惊人'], 'not said again')
// The child\\u2019s own idiom, not one of the pen\\u2019s, joins by its first sound.
heardBy(page, '人山人海', '')
same([page.verdict, page.answer, page.score], ['接上了', '人山人海', 2], 'one of the child\\u2019s')
// One that begins with another sound does not join, nor the same idiom again.
next.fire()
heardBy(page, '三心二意', '')
var THINK = '接不上，再想一想'
same([page.verdict, page.score, tts.slice(-1)[0][0]], ['没接上', 2, THINK], 'not joined')
page.nextAtOnce()
heardBy(page, page.current[0], '')
same(tts.slice(-1)[0][0], '接不上，再想一想', 'the same idiom again is not a chain')
page.nextAtOnce()
// Ten seconds with an answer that never comes: the pen gives one, and it begins with the sound.
var sound = page.current[2]
wait.fire()
same([page.view, page.current[1], page.cueSaid, tts.slice(-1)[0][0].slice(0, 2)],
    ['ask', page.current[1], true, '接，'], 'one is given')
same(page.current[1], sound, 'it begins with the sound asked for')
same(page.score, 2, 'a given one is not the child\\u2019s')
page.keyTapped('up')
same(tts.slice(-2), ['stop', [page.current[0], 'zh-CN']], 'a tap reads the idiom again')
// Back goes to the shelves; nothing of the play runs.
page.keyHeld('up'); page.keyHeld('down'); page.keyReleased('up'); page.keyReleased('down')
same([page.view, page.headerRight(), posted.slice(-1)[0][0], lit.slice(-1)[0]],
    ['menu', '3/3', 'recite-stop', true], 'back, and stopped; the frame stays where it was')
"""
    )
