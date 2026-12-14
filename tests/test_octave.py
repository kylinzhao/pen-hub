"""OCTAVE, the music toolbox of the music room (docs/research/plays/octave.md).

The pen is not here, so its helper runs on this Mac the way the hook runs it
on the pen: `octave_once.sh <verb>` with the request body in `$WORK/<verb>.in`,
and its tools from the environment as contract §3 says (`PENT`, `ARECORD`,
`APLAY`, `WORK`). The microphone is a stand-in that sings a steady tone in real
time, the speaker one that throws the sound away, and pentools is the committed
sources built for this Mac when they are the 0.2 of contract §5 and a stand-in
of that contract until they are. The pages cannot run here at all: their checks
hold them to the kit, to JavaScript 5, to the strings the design shows, and to
the verbs the dispatcher answers.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
HELPER = UNIFIED / "octave_once.sh"
USB_LIMIT = 49152  # tools/pen_batch.sh MAX_USB_BYTES
ES6 = re.compile(r"\b(?:let|const)\s+\w|\)\s*=>|\b=>\s*\{|`[^`]*`")

# The pen's tools, as stand-ins: one program, named by its first word.
STUB = r"""
import json, os, sys, time

role, argv = sys.argv[1], sys.argv[2:]
stdin, stdout = sys.stdin.buffer, sys.stdout.buffer


def arg(name, default=None):
    for a in argv:
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return default


def put(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def ctrl(path):
    try:
        with open(path) as f:
            return dict(line.strip().split("=", 1) for line in f if "=" in line)
    except OSError:
        return {}


log = os.environ.get("OCTAVE_STUB_LOG")
if log:
    with open(log, "a") as f:
        f.write(role + " " + json.dumps(argv) + "\n")

if role == "arecord":
    import math, struct
    if os.environ.get("OCTAVE_STUB_NOMIC"):
        sys.exit(1)  # the pen's microphone found busy: Device or resource busy
    rate = int(argv[argv.index("-r") + 1])
    chunk, hz, t = rate // 50, float(os.environ.get("OCTAVE_STUB_HZ", "220")), 0
    due = time.monotonic()
    while True:
        tone = [int(9000 * math.sin(2 * math.pi * hz * (t + i) / rate)) for i in range(chunk)]
        stdout.write(b"".join(struct.pack("<h", s) for s in tone))
        stdout.flush()
        t += chunk
        due += chunk / rate
        rest = due - time.monotonic()
        if rest > 0:
            time.sleep(rest)
elif role == "aplay":
    while stdin.read(4096):
        pass
elif role == "pentools":
    cmd = argv[:2]
    if not cmd:
        print(json.dumps({"ok": True, "pentools": "0.2"}))
    elif cmd[:2] in (["analyz", "hold"], ["analyz", "range"]):
        path, t, k = arg("o"), 0.0, 0
        while True:
            data = stdin.read(640)
            if not data:
                break
            t += len(data) / 32000
            k += 1
            if k % 5 == 0:
                st = {"seq": k, "t": round(t, 2), "on": 1, "f": 220.0, "midi": 57.0, "n": 57,
                      "note": "A3", "cents": 3, "clar": 0.98, "rms": 0.2, "phase": "sing",
                      "dur": round(t, 2), "off": 3, "wob": 4.2, "drift": -1.5, "vib_hz": 0.0,
                      "vib": 0.0}
                if t >= 2.0:
                    st["score"], st["stars"] = 93, 3
                st["track"] = [[round(t - j * 0.05, 2), 3] for j in range(min(120, k // 5))]
                if cmd[1] == "range":
                    st.update(lo=45, hi=72, span=27, cur=57, hold=0.6, voice="男高音")
                put(path, st)
        st["phase"] = "done"
        put(path, st)
    elif cmd[0] == "scope":
        path, t, k = arg("o"), 0.0, 0
        while True:
            data = stdin.read(800)
            if not data:
                break
            t += len(data) / 32000
            k += 1
            put(path, {"seq": k, "t": round(t, 2), "on": 1, "note": "A4", "db": -20,
                       "peakdb": -18, "b": [50] * 32, "p": [50] * 32, "w": [0] * 64,
                       "c": [50] * 12, "root": 9, "minor": 1, "conf": 0.6, "cent": 0.5,
                       "hit": k // 40, "h": [-20] * 80})
    elif cmd[:2] == ["synth", "metro"]:
        bpm = float(arg("bpm", 120))
        beats, sub = int(arg("sig", "4/4").split("/")[0]), int(arg("sub", 1))
        path, c, beat, bar, k = arg("o"), ctrl(arg("cfg")), -1, 1, 0
        while c.get("stop") != "1":
            time.sleep(60 / bpm)
            beat, k = beat + 1, k + 1
            if beat >= beats:
                beat, bar = 0, bar + 1
            put(path, {"seq": k, "beat": beat, "bar": bar, "beats": beats, "sub": sub,
                       "bpm": bpm, "t": 0.0})
            c = ctrl(arg("cfg"))
    elif cmd[:2] == ["synth", "drone"]:
        c = ctrl(arg("cfg"))
        while c.get("stop") != "1":
            time.sleep(0.25)
            stdout.write(bytes(8000))
            stdout.flush()
            c = ctrl(arg("cfg"))
    elif cmd[:2] == ["synth", "seq"]:
        seq = json.loads(stdin.read())
        end = max(s + d for s, _, d, _ in seq["events"])
        left = int(end * seq["rate"])
        while left > 0:
            piece = min(left, seq["rate"] // 10)
            stdout.write(bytes(2 * piece))
            stdout.flush()
            left -= piece
            if os.environ.get("OCTAVE_STUB_PACE") == "1":
                time.sleep(0.1)
    else:
        sys.exit(2)
"""


def engine(host: str, bin_dir: Path) -> str:
    """pentools as contract §5 says: the Mac build when it is 0.2, else the stand-in."""
    health = subprocess.run([host, "health"], capture_output=True, text=True, timeout=20)
    try:
        version = tuple(int(part) for part in json.loads(health.stdout)["pentools"].split("."))
    except (ValueError, KeyError):
        return str(bin_dir / "pentools")
    return host if version >= (0, 2) else str(bin_dir / "pentools")


class Toolbox:
    """The helper, run the way the hook runs it: the body in its file, the answer on stdout."""

    def __init__(self, env: dict[str, str], home: Path):
        self.env, self.home = env, home
        self.work = home / "work"

    def run(self, verb: str, body: object = None) -> dict:
        self.work.mkdir(exist_ok=True)
        inbox = self.work / f"{verb}.in"
        if body is None:
            inbox.unlink(missing_ok=True)
        else:
            inbox.write_text(body if isinstance(body, str) else json.dumps(body))
        done = subprocess.run(
            ["sh", str(HELPER), verb], env=self.env, capture_output=True, text=True, timeout=30
        )
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)

    def state(self, name: str) -> dict | None:
        try:
            return json.loads((self.work / f"{name}.json").read_text())
        except (OSError, ValueError):
            return None

    def wait_state(self, name: str, until, timeout: float = 6.0) -> dict:
        """The first state of `name` that `until` accepts."""
        deadline = time.monotonic() + timeout
        while True:
            state = self.state(name)
            if state and until(state):
                return state
            assert time.monotonic() < deadline, (name, state)
            time.sleep(0.05)

    def pids(self, group: str) -> dict[str, int]:
        """A running group's programs by role, as the helper files them."""
        try:
            lines = (self.work / f"octave-{group}.pid").read_text().splitlines()
        except OSError:
            return {}
        return {role: int(pid) for role, pid in (line.split() for line in lines if line.strip())}

    def gone(self, pids: dict[str, int]) -> bool:
        return not any(self.alive(pid) for pid in pids.values())

    def running(self) -> list[str]:
        """The processes of this test's own stand-ins and work directory, from ps."""
        out = subprocess.run(
            ["ps", "-axo", "pid=,args="], capture_output=True, text=True, timeout=20
        )
        return [line for line in out.stdout.splitlines() if str(self.home) in line]

    def alive(self, pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True


@pytest.fixture
def octave(pentools_host, tmp_path) -> Toolbox:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "stub.py").write_text(STUB)
    for name in ("arecord", "aplay", "pentools"):
        stub = bin_dir / name
        stub.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{bin_dir / "stub.py"}" {name} "$@"\n')
        stub.chmod(0o755)
    return Toolbox(
        {
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "PENT": engine(pentools_host, bin_dir),
            "ARECORD": str(bin_dir / "arecord"),
            "APLAY": str(bin_dir / "aplay"),
            "WORK": str(tmp_path / "work"),
            "OCTAVE_DB": str(tmp_path / "octave" / "octave.db"),
        },
        tmp_path,
    )


def test_the_db_keeps_what_the_pages_save_and_answers_null_for_a_missing_key(octave):
    saved = {
        "home_last": "scale",
        "beat_bpm": 100,
        "settings": {"a4": 440, "naming": "auto"},
        "hold_hist": [{"note": "A3", "score": 93}],
        "chord_style": "strum",
    }
    assert octave.run("octave-db", {"set": saved}) == {"ok": True}
    assert octave.run("octave-db", {"set": {"home_last": "beat"}}) == {"ok": True}

    got = octave.run(
        "octave-db",
        {"get": ["home_last", "hold_hist", "settings", "beat_bpm", "chord_style", "never_saved"]},
    )

    assert got == {"ok": True, "values": {**saved, "home_last": "beat", "never_saved": None}}


@pytest.mark.parametrize(
    "body,error",
    [
        ({"set": {"ear 音程": 1}}, "bad_key"),
        ({"set": {"x" * 41: 1}}, "bad_key"),
        ({"set": {"big": "0" * 6001}}, "too_big"),
        ({"set": [1, 2]}, "bad_body"),
        ({"get": {"a": 1}}, "bad_body"),
        ("not json", "bad_body"),
    ],
)
def test_the_db_refuses_what_its_pages_never_send(octave, body, error):
    assert octave.run("octave-db", body) == {"ok": False, "error": error}


def test_a_sequence_plays_at_once_and_says_when_it_ended(octave):
    events = [[0, 60, 0.3, 0.9], [0.3, 64, 0.3, 0.9], [0.6, 67, 0.3, 0.9], [0.9, 72, 0.6, 0.9]]
    started = time.monotonic()
    answer = octave.run("octave-play", {"events": events, "wave": "piano"})

    assert answer["ok"] is True and isinstance(answer["t0"], int)
    assert time.monotonic() - started < 3, (
        "the answer does not wait for the sound (three seconds on a loaded Mac)"
    )
    assert octave.state("octave-play") == {"done": False, "t0": answer["t0"]}
    seq = json.loads((octave.work / "octave-play.seq").read_text())
    assert seq == {"rate": 16000, "wave": "piano", "gain": 0.9, "events": events}
    done = octave.wait_state("octave-play", lambda s: s["done"])
    assert done == {"done": True, "t0": answer["t0"]}
    assert octave.running() == []


def test_a_stopped_sequence_is_done_under_its_own_t0(octave):
    events = [[0, 60, 20, 0.9]]
    first = octave.run("octave-play", {"events": events, "wave": "sine"})
    assert octave.run("octave-stop", {"what": "play"}) == {"ok": True}
    assert octave.state("octave-play") == {"done": True, "t0": first["t0"]}

    second = octave.run("octave-play", {"events": events, "wave": "sine"})

    assert second["t0"] > first["t0"]
    deadline = time.monotonic() + 8
    state = octave.state("octave-play")
    while not state["done"] and time.monotonic() < deadline:
        assert state["t0"] == second["t0"], "the first run's end never stands for the second"
        time.sleep(0.02)
        state = octave.state("octave-play")
    assert state == {"done": True, "t0": second["t0"]}, "the second run ends by itself"
    assert octave.pids("play") == {} and octave.running() == []


@pytest.mark.parametrize(
    "body,error",
    [
        ({"events": [[0, 60, 0.3, 0.9]] * 513, "wave": "piano"}, "too_many"),
        ({"events": [[0, 60, 0.3]], "wave": "piano"}, "bad_events"),
        ({"events": [[0, "60", 0.3, 0.9]], "wave": "piano"}, "bad_events"),
        ({"events": [[0, 60, 0.3, 0.9]], "wave": "brass"}, "bad_wave"),
        ({"events": [[0, 60, 0.3, 0.9]]}, "bad_wave"),
        ({"events": [[30, 60, 40, 0.9]], "wave": "piano"}, "bad_events"),
        ({"events": [[0, 60, 0.3, 0.9, 1]], "wave": "piano"}, "bad_events"),
        ({"events": [[0, 60, 0.3, 0.9]], "wave": "piano", "a4": 300}, "bad_a4"),
        ({}, "bad_wave"),
    ],
)
def test_a_sequence_the_engine_would_not_take_is_refused_and_never_started(octave, body, error):
    assert octave.run("octave-play", body) == {"ok": False, "error": error}
    assert octave.pids("play") == {} and octave.state("octave-play") is None


def test_the_metronome_and_the_drone_start_at_once_take_turns_and_stop_clean(octave):
    started = time.monotonic()
    first = octave.run("octave-start", {"tool": "metro", "bpm": 240, "sig": "7/8", "sub": 2})

    assert first["ok"] is True and time.monotonic() - started < 3
    metro = octave.wait_state("octave-metro", lambda s: s["seq"] >= 2)
    assert (metro["bpm"], metro["beats"], metro["sub"]) == (240, 7, 2)
    old = octave.pids("metro")
    assert set(old) == {"s", "a", "w"}, "the engine, the speaker and the shell that holds them"

    again = octave.run("octave-start", {"tool": "metro", "bpm": 240, "sig": "7/8", "sub": 2})

    assert again["ok"] is True and again["t0"] >= first["t0"]
    new = octave.pids("metro")
    assert set(new) == {"s", "a", "w"} and not set(new.values()) & set(old.values()), (
        "twice is once again, not two"
    )
    assert octave.gone(old), "the first metronome is gone, and the shell that held it"

    drone = octave.run("octave-start", {"tool": "drone", "root": 55, "timbre": "organ"})

    assert drone["ok"] is True
    assert octave.pids("metro") == {} and set(octave.pids("drone")) == {"s", "a", "w"}, (
        "the speaker changed hands"
    )
    assert octave.state("octave-drone") == {"on": 1, "root": 55, "timbre": "organ"}
    running = octave.pids("drone")
    assert len(octave.running()) == 2, "ps sees the drone's engine and its speaker"

    assert octave.run("octave-stop", {"what": "all"}) == {"ok": True}

    assert octave.gone(running) and octave.running() == [], "nothing of it is left"
    assert octave.state("octave-drone") == {"on": 0}


def test_the_microphone_hears_a_steady_tone_and_scores_a_held_note(octave):
    started = time.monotonic()
    answer = octave.run("octave-start", {"tool": "hold", "a4": 440})

    assert answer["ok"] is True and time.monotonic() - started < 3
    singing = octave.wait_state("octave-hold", lambda s: s["phase"] == "sing", timeout=4.0)
    assert singing["note"] == "A3", "220 Hz, the tone the stand-in sings"
    time.sleep(max(0.0, started + 2.6 - time.monotonic()))
    # The engine always writes a score key, 0 until the note has lasted two seconds:
    # wait for the judgement, not for the key.
    held = octave.wait_state("octave-hold", lambda s: s["score"] > 0, timeout=3.0)
    assert isinstance(held["score"], int) and 0 <= held["score"] <= 100 and held["phase"] == "sing"

    assert octave.run("octave-stop", {"what": "capture"}) == {"ok": True}

    assert octave.pids("capture") == {} and octave.running() == []
    assert octave.state("octave-hold")["score"] == held["score"], "the last state keeps the score"


def test_a_busy_microphone_is_said_at_once_and_nothing_is_left(octave):
    # The pen's microphone is one device: an arecord that finds it busy is gone
    # in a few hundredths of a second (measured on the pen, 2026-12-15).
    octave.env["OCTAVE_STUB_NOMIC"] = "1"
    started = time.monotonic()

    assert octave.run("octave-start", {"tool": "hold", "a4": 440}) == {
        "ok": False,
        "error": "no_mic",
    }

    assert time.monotonic() - started < 2
    assert octave.state("octave-hold") is None
    assert octave.pids("capture") == {} and octave.running() == []


def test_the_speaker_waits_for_the_microphone_to_let_go(octave):
    assert octave.run("octave-start", {"tool": "scope", "gain": 3})["ok"] is True
    octave.wait_state("octave-scope", lambda s: s["seq"] >= 2)

    started = time.monotonic()
    answer = octave.run("octave-start", {"tool": "metro", "bpm": 200})

    assert answer["ok"] is True
    assert time.monotonic() - started >= 0.25, (
        "the pen needs 0.3 s between its microphone and its speaker"
    )
    assert octave.pids("capture") == {} and set(octave.pids("metro")) == {"s", "a", "w"}
    assert octave.run("octave-stop", {"what": "all"}) == {"ok": True}
    assert octave.running() == []


@pytest.mark.parametrize(
    "body,error",
    [
        ({"tool": "orchestra"}, "bad_tool"),
        ({}, "bad_tool"),
        ({"tool": "metro", "bpm": 19}, "bad_bpm"),
        ({"tool": "metro", "bpm": "fast"}, "bad_bpm"),
        ({"tool": "metro", "sig": "4/3"}, "bad_sig"),
        ({"tool": "metro", "sub": 5}, "bad_sub"),
        ({"tool": "metro", "bpm": "120;id"}, "bad_bpm"),
        ({"tool": "drone", "root": 99}, "bad_root"),
        ({"tool": "drone", "timbre": "kazoo"}, "bad_timbre"),
        ({"tool": "scope", "gain": 31}, "bad_gain"),
        ({"tool": "hold", "a4": 300}, "bad_a4"),
    ],
)
def test_a_start_the_pen_could_not_honour_is_refused_and_starts_nothing(octave, body, error):
    assert octave.run("octave-start", body) == {"ok": False, "error": error}
    assert octave.running() == []
    assert [group for group in ("capture", "metro", "drone", "play") if octave.pids(group)] == []


def test_stopping_what_does_not_run_is_fine_and_an_unknown_what_is_refused(octave):
    assert octave.run("octave-stop", {"what": "all"}) == {"ok": True}
    assert octave.run("octave-stop") == {"ok": True}
    assert octave.run("octave-stop", {"what": "tuner"}) == {"ok": False, "error": "bad_what"}
    assert octave.run("octave-tune") == {"ok": False, "error": "bad_verb"}


def test_the_helper_is_posix_shell_and_the_dispatcher_hands_it_its_verbs():
    text = HELPER.read_text(encoding="utf-8")

    subprocess.run(["sh", "-n", str(HELPER)], check=True)
    if shutil.which("dash"):
        subprocess.run(["dash", "-n", str(HELPER)], check=True)
    assert not re.search(r"^\s*local\s", text, re.M), "busybox ash has no local"
    assert not re.search(r"^\s*\w+=\(", text, re.M), "busybox ash has no arrays"
    assert "$'" not in text
    assert "killall curl" not in text and "killall -q curl" not in text
    assert len(text.encode()) < USB_LIMIT

    dispatcher = (UNIFIED / "pen_cmd.sh").read_text(encoding="utf-8")
    line = 'octave-*) exec "$UNIFIED/octave_once.sh" "$verb" ;;'
    assert line in dispatcher
    # The default case is the lone `*)`; a play's own `rec-*)` or `tuner-*)` also ends in `*)`.
    default_case = dispatcher.index("\n    *)\n") + 1
    assert dispatcher.index(line) < default_case, "the default case comes last"


def page_text(name: str) -> str:
    return (UNIFIED / name).read_text(encoding="utf-8")


def table(page: str, name: str):
    """A table a page declares as `property var <name>: [ ... ]`, which it writes as JSON."""
    text = page_text(page)
    marker = f"property var {name}: "
    return json.JSONDecoder().raw_decode(text[text.index(marker) + len(marker) :])[0]


# The pages built so far; the home lists all twelve, and a step adds the ones it builds.
PAGES = sorted(path.name for path in UNIFIED.glob("Octave*.qml"))
SHOWN = {
    "OctaveHome.qml": [
        "音乐工具箱 OCTAVE",
        "十一合一",
        "口袋里的音乐工具箱",
        "调音",
        "长音",
        "音阶",
        "和弦",
        "指法",
        "节拍",
        "敲击",
        "音域",
        "频谱",
        "练耳",
        "持续音",
        "设置",
    ],
    "OctaveScalePage.qml": [
        "音阶与调式",
        "主音",
        "级数",
        "播放",
        "停止",
        "大调五声",
        "弗里几亚",
        "Chromatic",
    ],
    "OctaveChordPage.qml": [
        "和弦与进行",
        "和弦",
        "进行",
        "根音",
        "柱式",
        "扫弦",
        "琶音",
        "播放进行",
        "五十年代",
        "半减七",
        "Imaj7",
    ],
    "OctaveFretPage.qml": [
        "指法",
        "吉他",
        "尤克里里",
        "大三",
        "半减七",
        "扫弦",
        "琶音",
        "省略五音",
        "品",
    ],
    "OctaveBeatPage.qml": [
        "节拍器",
        "开始",
        "停止",
        "拍号",
        "细分",
        "四分",
        "八分",
        "三连",
        "十六",
        "BPM",
        "2/4",
        "12/8",
    ],
    "OctaveTapPage.qml": [
        "敲测速度",
        "敲键",
        "拍手",
        "敲 一下",
        "交给节拍器",
        "已锁定",
        "BPM",
        "微调",
    ],
    "OctaveDronePage.qml": [
        "持续音",
        "调",
        "坦布拉",
        "管风琴",
        "弦乐",
        "正弦",
        "播放",
        "停止",
        "跟唱测一下",
        "偏差",
        "颤音",
        "没有听到声音，再试一次",
    ],
    "OctaveHoldPage.qml": [
        "长音稳定度",
        "目标",
        "自动",
        "偏差",
        "抖动",
        "漂移",
        "颤音",
        "轨迹",
        "仪表",
        "历史",
        "开始",
        "停止",
    ],
    "OctaveRangePage.qml": [
        "音域测试",
        "最高",
        "最低",
        "正在唱",
        "跨度",
        "声部",
        "清空重测",
        "7 个半音",
    ],
    "OctaveScopePage.qml": [
        "声音可视化",
        "灵敏度",
        "绽放",
        "频谱",
        "波形",
        "火花",
        "音级",
        "电平",
        "冻结",
        "减弱闪烁",
        "小调",
        "大调",
    ],
    "OctaveEarPage.qml": [
        "练耳",
        "音程",
        "和弦",
        "音级",
        "纯八度",
        "小三度",
        "减五度",
        "大三",
        "半减七",
        "定调",
        "重放",
        "下一题",
        "答对了",
        "连对",
        "最佳",
        "旋律",
        "节奏",
        "四分",
        "八八",
        "休八",
        "三连",
        "填满",
    ],
    "OctaveSettingsPage.qml": [
        "设置",
        "标准音 A4",
        "音量",
        "亮度",
        "闪烁",
        "减弱",
        "音名写法",
        "自动",
        "乐器",
        "尤克里里",
        "惯用手",
        "左手",
        "语言",
        "English",
        "说明书",
        "回主页",
    ],
}


def test_every_octave_page_is_javascript_5_on_the_page_skeleton():
    assert PAGES, "the toolbox has pages"
    for name in PAGES:
        text = page_text(name)
        assert not ES6.search(text), name
        assert len(text.encode()) < USB_LIMIT, name
        assert not set("♯♭♪♫●") & set(text), f"{name}: the pen's font is not known to have these"
        for kept in [
            "import QtQuick 2.9",
            'import "qrc:/sogou/qmls/AppUI"',
            'import "qrc:/sogou/qmls/settings"',
            'import "PenKit.js" as Kit',
            "width: AppTheme.currentTheme.var_screen_width",
            "height: AppTheme.currentTheme.var_screen_height",
            "property bool slidePopEnabled: true",
            "property bool hideStockStatusBar: true",
            "PenSettings.pageStack.pop()",
        ]:
            assert kept in text, (name, kept)
        assert "ttsManager.play(" not in text, name
    assert "Timer" not in page_text("OctaveHome.qml"), "nothing runs on its own at rest"
    for shown in SHOWN["OctaveHome.qml"]:
        assert shown in page_text("OctaveHome.qml"), shown


@pytest.mark.parametrize(
    "name",
    [
        "OctaveScalePage.qml",
        "OctaveChordPage.qml",
        "OctaveFretPage.qml",
        "OctaveBeatPage.qml",
        "OctaveTapPage.qml",
        "OctaveDronePage.qml",
        "OctaveHoldPage.qml",
        "OctaveRangePage.qml",
        "OctaveScopePage.qml",
        "OctaveEarPage.qml",
        "OctaveSettingsPage.qml",
    ],
)
def test_the_pages_show_what_the_design_shows(name):
    for shown in SHOWN[name]:
        assert shown in page_text(name), (name, shown)


def test_the_home_has_a_tile_for_every_page_built_so_far():
    home = page_text("OctaveHome.qml")
    for name in PAGES:
        if name != "OctaveHome.qml":
            assert f'["{name}"' in home, f"{name} has no tile on the toolbox home"


def test_the_toolbox_opens_each_tool_and_the_tuner_with_its_ring():
    home = page_text("OctaveHome.qml")
    tools = re.findall(r'\["(\w+\.qml)",\s+"([^"]+)",\s+"(\w+)"', home)

    assert [label for _, label, _ in tools] == [
        "调音",
        "长音",
        "音阶",
        "和弦",
        "指法",
        "节拍",
        "敲击",
        "音域",
        "频谱",
        "练耳",
        "持续音",
        "设置",
    ]
    assert [tool for _, _, tool in tools] == [
        "tune",
        "hold",
        "scale",
        "chord",
        "fret",
        "beat",
        "tap",
        "range",
        "scope",
        "ear",
        "drone",
        "settings",
    ]
    assert (
        'PenSettings.pageStack.push(Qt.resolvedUrl("TunerPage.qml"), {"readout": "ring"})' in home
    )
    assert "PenSettings.pageStack.push(Qt.resolvedUrl(tile[0]))" in home
    for page, _, tool in tools[1:]:
        assert page == f"Octave{tool.capitalize()}Page.qml", (page, tool)
        if page in PAGES:
            assert (UNIFIED / page).is_file(), page


def test_every_verb_a_page_calls_is_one_the_helper_answers():
    dispatcher = page_text("pen_cmd.sh")
    for name in PAGES:
        for verb in set(re.findall(r'Kit\.post\("([\w-]+)"', page_text(name))):
            assert verb in {"octave-start", "octave-stop", "octave-play", "octave-db"}, (name, verb)
            assert 'exec "$UNIFIED/octave_once.sh" "$verb"' in dispatcher
        for state in set(re.findall(r'Kit\.readState\("([\w.-]+)"', page_text(name))):
            assert re.fullmatch(r"octave-[a-z]+", state), (name, state)


def test_the_scale_page_holds_the_fourteen_scales_of_the_design():
    assert table("OctaveScalePage.qml", "scales") == [
        ["major", "大调", "Major", [0, 2, 4, 5, 7, 9, 11]],
        ["natmin", "自然小调", "Natural minor", [0, 2, 3, 5, 7, 8, 10]],
        ["harmin", "和声小调", "Harmonic minor", [0, 2, 3, 5, 7, 8, 11]],
        ["melmin", "旋律小调", "Melodic minor", [0, 2, 3, 5, 7, 9, 11]],
        ["dorian", "多利亚", "Dorian", [0, 2, 3, 5, 7, 9, 10]],
        ["phrygian", "弗里几亚", "Phrygian", [0, 1, 3, 5, 7, 8, 10]],
        ["lydian", "利底亚", "Lydian", [0, 2, 4, 6, 7, 9, 11]],
        ["mixolydian", "混合利底亚", "Mixolydian", [0, 2, 4, 5, 7, 9, 10]],
        ["locrian", "洛克里亚", "Locrian", [0, 1, 3, 5, 6, 8, 10]],
        ["majpent", "大调五声", "Major pentatonic", [0, 2, 4, 7, 9]],
        ["minpent", "小调五声", "Minor pentatonic", [0, 3, 5, 7, 10]],
        ["blues", "布鲁斯", "Blues", [0, 3, 5, 6, 7, 10]],
        ["wholetone", "全音阶", "Whole tone", [0, 2, 4, 6, 8, 10]],
        ["chromatic", "半音阶", "Chromatic", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]],
    ]


def test_the_chord_page_holds_the_fifteen_chords_and_the_six_progressions_of_the_design():
    assert table("OctaveChordPage.qml", "chords") == [
        ["maj", "大三", "", [0, 4, 7]],
        ["m", "小三", "m", [0, 3, 7]],
        ["dim", "减三", "dim", [0, 3, 6]],
        ["aug", "增三", "+", [0, 4, 8]],
        ["sus2", "挂二", "sus2", [0, 2, 7]],
        ["sus4", "挂四", "sus4", [0, 5, 7]],
        ["six", "大六", "6", [0, 4, 7, 9]],
        ["m6", "小六", "m6", [0, 3, 7, 9]],
        ["dom7", "属七", "7", [0, 4, 7, 10]],
        ["maj7", "大七", "maj7", [0, 4, 7, 11]],
        ["m7", "小七", "m7", [0, 3, 7, 10]],
        ["m7b5", "半减七", "m7b5", [0, 3, 6, 10]],
        ["dim7", "减七", "dim7", [0, 3, 6, 9]],
        ["add9", "加九", "add9", [0, 4, 7, 14]],
        ["nine", "属九", "9", [0, 4, 7, 10, 14]],
    ]

    progressions = table("OctaveChordPage.qml", "progressions")

    assert [
        (p["id"], p["zh"], p["deg"], p["inC"], p["bpm"], p["pattern"]) for p in progressions
    ] == [
        ("canon", "卡农", "I V vi iii IV I IV V", "C G Am Em F C F G", 80, "arp"),
        ("pop", "流行", "I V vi IV", "C G Am F", 96, "block"),
        ("jazz", "爵士", "ii7 V7 Imaj7", "Dm7 G7 Cmaj7", 110, "swing"),
        ("fifties", "五十年代", "I vi IV V", "C Am F G", 100, "block"),
        (
            "blues",
            "布鲁斯",
            "I7 I7 I7 I7 IV7 IV7 I7 I7 V7 IV7 I7 V7",
            "C7 C7 C7 C7 F7 F7 C7 C7 G7 F7 C7 G7",
            100,
            "swing",
        ),
        ("sensitive", "感人", "vi IV I V", "Am F C G", 88, "block"),
    ]
    suffix = {kind: sfx for kind, _, sfx, _ in table("OctaveChordPage.qml", "chords")}
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    for p in progressions:
        built = [
            names[root] + suffix[kind] for root, kind in zip(p["roots"], p["kinds"], strict=True)
        ]
        assert " ".join(built) == p["inC"], p["id"]
        assert len(p["roots"]) == len(p["deg"].split()), p["id"]


def bake_module():
    """scripts/bake_fret.py as a module, as the page gets its shapes from it."""
    spec = importlib.util.spec_from_file_location("bake_fret", ROOT / "scripts/bake_fret.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_fret_bake_gives_the_shapes_the_design_worked_out():
    bake = bake_module()

    assert bake.worked() == []

    shapes = bake.bake()
    for (instrument, root, kind), (want, _root_string) in bake.CHECKS.items():
        got = shapes[instrument]["shapes"][f"{root}_{kind}"][0]
        assert got == want or (root, kind, got) == ("G", "maj", "320033"), (
            instrument,
            root,
            kind,
            got,
        )


def test_the_committed_voicings_are_what_the_bake_bakes_and_stay_small():
    bake = bake_module()
    path = UNIFIED / "data/fret_voicings.json"
    text = path.read_text(encoding="utf-8")

    assert text == json.dumps(bake.bake(), ensure_ascii=False, separators=(",", ":")) + "\n"
    assert len(text.encode()) < bake.MAX_BYTES == 30 * 1024
    for instrument, strings in (("guitar", 6), ("ukulele", 4)):
        shapes = json.loads(text)[instrument]["shapes"]
        assert len(shapes) == 12 * 15
        for shape, fingers in shapes.values():
            assert len(shape) == len(fingers) == strings


def test_every_baked_shape_is_the_chord_it_names():
    bake = bake_module()
    table = bake.bake()
    checked = 0
    for instrument, part in table.items():
        for key, (shape, fingers) in part["shapes"].items():
            root, kind = key.split("_")
            frets = [-1 if c == "x" else int(c) for c in shape]
            hand = [int(c) for c in fingers]
            heard = {
                (midi - bake.ROOTS.index(root)) % 12
                for midi, f in ((o + f, f) for o, f in zip(part["open"], frets, strict=True))
                if f >= 0
            }
            chord = {i % 12 for i in bake.CHORDS[kind]}
            assert 0 in heard, (instrument, key, shape, "no root")
            assert heard & {3, 4} or not chord & {3, 4}, (instrument, key, shape, "no third")
            assert chord - heard <= {7, 2}, (instrument, key, shape, "a tone left out")
            assert all(-1 <= f <= 9 for f in frets), (instrument, key, shape)
            assert all((f > 0) == (g > 0) for f, g in zip(frets, hand, strict=True)), (key, fingers)
            used = [g for g in hand if g]
            assert max(used, default=0) <= 5, (key, fingers)
            assert all(used.count(g) == 1 for g in set(used) - {1}), (
                key,
                fingers,
                "only a barre repeats",
            )
            checked += 1
    assert checked == 360


def test_the_fret_page_reads_the_baked_shapes_and_holds_the_fifteen_chords():
    assert table("OctaveFretPage.qml", "chords") == table("OctaveChordPage.qml", "chords")
    page = page_text("OctaveFretPage.qml")

    assert 'Qt.resolvedUrl("data/fret_voicings.json")' in page
    assert "data/fret_voicings.json" in (ROOT / "scripts/bake_fret.py").read_text(encoding="utf-8")
    assert "JSON.parse" in page and 'hand === "left"' in page


def test_the_beat_page_holds_the_signatures_and_the_subdivisions_of_the_design():
    assert table("OctaveBeatPage.qml", "signatures") == {
        "2/4": [2, [2, 0]],
        "3/4": [3, [2, 0, 0]],
        "4/4": [4, [2, 0, 1, 0]],
        "5/4": [5, [2, 0, 0, 1, 0]],
        "6/8": [2, [2, 2]],
        "7/8": [7, [2, 0, 2, 0, 2, 0, 0]],
        "12/8": [4, [2, 2, 2, 2]],
    }
    assert table("OctaveBeatPage.qml", "signatureNames") == [
        "2/4",
        "3/4",
        "4/4",
        "5/4",
        "6/8",
        "7/8",
        "12/8",
    ]
    assert table("OctaveBeatPage.qml", "subdivisions") == [
        [1, "四分"],
        [2, "八分"],
        [3, "三连"],
        [4, "十六"],
    ]
    beat = page_text("OctaveBeatPage.qml")
    assert "Math.max(20, Math.min(300, page.bpm + delta))" in beat, "20 to 300 BPM"
    assert "page.signatures[page.sig][1]" in beat, "the accents drive the pills"
    assert 'JSON.stringify({tool: "metro", bpm: page.bpm, sig: page.sig, sub: page.sub})' in beat


def test_the_tap_page_hands_its_tempo_to_the_metronome_page():
    tap = page_text("OctaveTapPage.qml")
    beat = page_text("OctaveBeatPage.qml")

    assert "property int startBpm: 0" in beat and "page.bpm = page.startBpm" in beat
    assert (
        'PenSettings.pageStack.push(Qt.resolvedUrl("OctaveBeatPage.qml"), '
        '{"startBpm": Math.round(page.shown())})' in tap
    )
    assert "beat_bpm: page.shown()" in tap
    assert 'JSON.stringify({tool: "tap"})' in tap and 'Kit.readState("octave-tap"' in tap


def page_functions(name: str, wanted: tuple[str, ...]) -> str:
    """Functions of a page as JavaScript 5 text, to run outside QML."""
    text = page_text(name)
    out = []
    for function in wanted:
        found = re.search(rf"\n    function {function}\([^)]*\) {{.*?\n    \}}\n", text, re.S)
        assert found, (name, function)
        out.append(found.group(0))
    return "".join(out)


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's JavaScript")
@pytest.mark.parametrize(
    "gaps,bpm,locked",
    [
        ([500] * 7, 120.0, True),  # eight taps at 120 BPM lock it
        ([500, 600] * 4, 109.1, False),  # alternating: a tempo, no lock
        ([500, 500, 800], 0, False),  # 60% off: the list starts again with that one
        ([500, 500, 620], 120.0, False),  # 24% off: left out, the list stands
        ([500, 500], 120.0, False),  # too few to lock
    ],
)
def test_the_tap_estimator_locks_a_steady_tempo_and_starts_again_off_one(gaps, bpm, locked):
    kept_after = 1 if gaps == [500, 500, 800] else min(len(gaps), 8)

    script = (
        "var page = {gaps: [], bpm: 0, stability: 0, locked: false, last: 0, glow: false};\n"
        "function setLocked(v) { page.locked = v }\n"
        "var idle = {restart: function() {}}, press = {restart: function() {}};\n"
        + page_functions("OctaveTapPage.qml", ("median", "addGap", "measure"))
        + "var at = 1000000;\n"
        + "page.tap = function(t) {}\n"
        "page.last = at;\n"
        + "".join(f"at += {gap}; addGap({gap});\n" for gap in gaps)
        + "console.log(JSON.stringify([Math.round(page.bpm * 10) / 10, "
        "page.locked, page.gaps.length]));\n"
    )
    done = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, timeout=30, check=True
    )

    got_bpm, got_locked, kept = json.loads(done.stdout)
    assert (got_bpm, got_locked) == (bpm, locked), done.stdout
    assert kept == kept_after, done.stdout


def test_the_drone_page_holds_the_four_timbres_and_starts_the_engine_with_them():
    page = page_text("OctaveDronePage.qml")

    assert table("OctaveDronePage.qml", "timbres") == [
        ["tanpura", "坦布拉"],
        ["organ", "管风琴"],
        ["string", "弦乐"],
        ["sine", "正弦"],
    ]
    assert (
        'JSON.stringify({tool: "drone", root: page.rootMidi + page.key, '
        "timbre: page.timbres[page.timbre][0], a4: page.a4})"
    ) in page
    assert 'JSON.stringify({tool: "hold", a4: page.a4})' in page, "跟唱 listens the way 长音 does"
    assert "readonly property int listenMs: 4000" in page


def test_the_hold_and_range_pages_listen_and_keep_what_the_design_says():
    hold = page_text("OctaveHoldPage.qml")
    span = page_text("OctaveRangePage.qml")

    assert 'JSON.stringify({tool: "hold", a4: page.a4})' in hold
    assert 'Kit.readState("octave-hold"' in hold and "interval: 83" in hold
    assert "set: {hold_target: page.target, hold_hist: page.hist}" in hold
    assert "page.hist.slice(-11)" in hold, "twelve takes at most"
    assert "s >= 90 ? 3 : (s >= 75 ? 2 : (s >= 60 ? 1 : 0))" in hold, "the stars of 3.2"
    assert hold.index("readonly property int centre") < hold.index("readonly property int semitone")
    assert "Math.abs(p[1]) <= 5" in hold, "green within five cents"

    assert 'JSON.stringify({tool: "range", a4: page.a4})' in span
    assert 'Kit.readState("octave-range"' in span
    assert "range_last: {lo: f.lo, hi: f.hi, span: f.span, voice: f.voice}" in span
    assert "readonly property int low: 36" in span and "readonly property int high: 84" in span
    assert "page.frame.span >= 7" in span, "a voice only from seven semitones"
    assert "aplay" not in span and "octave-play" not in span, (
        "no playback: the speaker cannot reach below C4"
    )


def test_the_scope_page_holds_the_six_modes_and_reads_the_engine_with_its_gain():
    assert table("OctaveScopePage.qml", "modes") == [
        "绽放",
        "频谱",
        "波形",
        "火花",
        "音级",
        "电平",
    ]
    assert table("OctaveScopePage.qml", "fifths") == [
        "C",
        "G",
        "D",
        "A",
        "E",
        "B",
        "F#",
        "Db",
        "Ab",
        "Eb",
        "Bb",
        "F",
    ]
    page = page_text("OctaveScopePage.qml")

    assert 'JSON.stringify({tool: "scope", gain: page.gain, a4: page.a4})' in page
    assert "Math.max(-6, Math.min(30, page.gain + delta))" in page, "-6 to +30 dB"
    assert 'Kit.readState("octave-scope"' in page and "page.hit >= 0 && !page.calm" in page
    # The engine names the key by the pitch class of its root (measured on its 0.2)
    assert '["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][r]' in page
    assert "page.frozen = !page.frozen" in page
    assert "set: {scope_mode: page.mode, scope_gain: page.gain}" in page


def test_the_ear_page_holds_the_cards_and_the_opening_order_of_the_design():
    assert table("OctaveEarPage.qml", "chords") == table("OctaveChordPage.qml", "chords")
    levels = {level["id"]: level for level in table("OctaveEarPage.qml", "levels")}

    assert [c[0] for c in levels["interval"]["cards"]] == [
        "P8",
        "P5",
        "M3",
        "m3",
        "P4",
        "M2",
        "m7",
        "M6",
        "d5",
        "M7",
        "m2",
        "m6",
    ]
    assert [c[2] for c in levels["interval"]["cards"]] == [12, 7, 4, 3, 5, 2, 10, 9, 6, 11, 1, 8]
    assert levels["interval"]["start"] == 4
    assert [c[0] for c in levels["chord"]["cards"]] == [
        "maj",
        "m",
        "dim",
        "aug",
        "dom7",
        "maj7",
        "m7",
        "m7b5",
        "dim7",
    ]
    assert levels["chord"]["start"] == 4
    # A chord card names its chord by where it stands in the table of 4.2
    chords = table("OctaveEarPage.qml", "chords")
    assert [chords[c[2]][0] for c in levels["chord"]["cards"]] == [
        c[0] for c in levels["chord"]["cards"]
    ]
    assert [c[0] for c in levels["degree"]["cards"]] == [
        "1",
        "3",
        "5",
        "2",
        "6",
        "4",
        "7",
        "b7",
        "b3",
        "b6",
        "#4",
        "b2",
    ]
    assert [c[2] for c in levels["degree"]["cards"]] == [0, 4, 7, 2, 9, 5, 11, 10, 3, 8, 6, 1]
    assert levels["degree"]["start"] == 3
    assert levels["melody"]["cards"] == levels["degree"]["cards"], "旋律 asks the degrees"
    assert levels["melody"]["start"] == 3
    assert [card[0] for card in levels["rhythm"]["cards"]] == [
        "四分",
        "八八",
        "休",
        "三连",
        "十六",
        "附点",
        "休八",
        "切分",
    ]
    assert [card[2] for card in levels["rhythm"]["cards"]] == [
        [0],
        [0, 0.5],
        [],
        [0, 0.333, 0.667],
        [0, 0.25, 0.5, 0.75],
        [0, 0.75],
        [0.5],
        [0.5, 1],
    ]
    assert levels["rhythm"]["start"] == 3, "四分, 两个八分 and 四分休止 to start"
    page = page_text("OctaveEarPage.qml")
    assert "events[i][1] + 12" in page, "a question sounds an octave above its keyboard"


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's JavaScript")
@pytest.mark.parametrize(
    "answers,unlocked,hist,streak",
    [
        ([1] * 8, 5, [], 8),  # eight right: a card opens and the count starts again
        ([0] + [1] * 7, 5, [], 7),  # seven of eight is enough
        ([0, 0] + [1] * 6, 4, [0, 0, 1, 1, 1, 1, 1, 1], 6),  # six is not
        ([1] * 8 + [1, 1, 1, 1, 1, 1, 1, 0], 6, [], 0),  # and again after the first
    ],
)
def test_a_new_ear_card_opens_at_seven_of_the_last_eight(answers, unlocked, hist, streak):
    script = "\n".join(
        [
            "var page = {level: 0, unlockedNow: false, levels: [{cards: new Array(12)}],",
            "  progress: [{unlocked: 4, hist: [], streak: 0, best: 0, right: 0, total: 0,",
            "   attempts: 0}]};",
            "function save() {}",
            page_functions("OctaveEarPage.qml", ("keep",)),
            *(f"keep({good:d});" for good in answers),
            "var p = page.progress[0];",
            "console.log(JSON.stringify([p.unlocked, p.hist, p.streak, p.best, "
            "p.right, p.total]));",
            "console.log(p.attempts);",
        ]
    )
    done = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, timeout=30, check=True
    )

    *got, attempts = done.stdout.split()
    assert json.loads(got[0]) == [
        unlocked,
        hist,
        streak,
        max_run(answers),
        sum(answers),
        len(answers),
    ]
    assert int(attempts) == (0 if unlocked > 4 else len(answers))


def max_run(answers):
    best = run = 0
    for good in answers:
        run = run + 1 if good else 0
        best = max(best, run)
    return best


def test_all_twelve_pages_of_the_toolbox_are_built():
    assert PAGES == [
        "OctaveBeatPage.qml",
        "OctaveChordPage.qml",
        "OctaveDronePage.qml",
        "OctaveEarPage.qml",
        "OctaveFretPage.qml",
        "OctaveHoldPage.qml",
        "OctaveHome.qml",
        "OctaveRangePage.qml",
        "OctaveScalePage.qml",
        "OctaveScopePage.qml",
        "OctaveSettingsPage.qml",
        "OctaveTapPage.qml",
    ]
    assert not list(UNIFIED.glob("Octave*.js")), "no page brought a helper of its own"


def test_the_settings_page_saves_each_change_and_leaves_volume_and_brightness_to_the_stock_app():
    page = page_text("OctaveSettingsPage.qml")

    assert "devManager.setVolume(page.volume * 10)" in page
    assert "devManager.setScrBrightness(page.brightness)" in page
    assert "configManager.volume" in page and "configManager.brightness" in page
    assert "Math.max(415, Math.min(446, page.a4 + delta))" in page, "A4 from 415 to 446 Hz"
    assert "Math.max(0, Math.min(10, page.volume + delta))" in page, "the volume in ten steps"
    assert "Math.max(1, Math.min(8, page.brightness + delta))" in page, "the brightness in eight"
    assert "readonly property int ringGap: 1200" in page, (
        "the reference rings at most once in 1.2 s"
    )
    assert (
        "settings: {a4: page.a4, volume: page.volume, brightness: page.brightness, "
        "flicker: page.flicker, naming: page.naming, instrument: page.instrument, "
        "hand: page.hand, lang: page.lang}"
    ) in page, "the ten rows of 3.12, less the two rows the stock app keeps"
    assert 'JSON.stringify({events: [[0, 69, 0.6, 0.9]], wave: "sine", a4: page.a4})' in page
    assert table("OctaveSettingsPage.qml", "meanings") == {
        "flicker": ["normal", "reduced"],
        "naming": ["#", "b", "auto"],
        "instrument": ["guitar", "ukulele"],
        "hand": ["right", "left"],
        "lang": ["zh", "en"],
    }
    # the sharp and the flat written as the pen's font has them
    assert '["#", "b", "自动"]' in page and "♯" not in page
    assert '["正常", "减弱"]' in page and '["吉他", "尤克里里"]' in page
    assert '["右手", "左手"]' in page and '["中文", "English"]' in page
    assert "component " not in page, "inline components are Qt 5.15; the pen has Qt 5.9"
    for name in PAGES:
        assert "component " not in page_text(name), name


def under_node(page: str, functions: tuple[str, ...], setup: str, runs: str) -> str:
    """A page's functions run by Node over a page of the caller's making; what they print."""
    script = "\n".join(
        [setup, page_functions(page, functions), runs, "console.log(JSON.stringify(seen));"]
    )
    done = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, timeout=120, check=True
    )
    return done.stdout


MELODY_RULES = """[3, 4, 6, 12].forEach(function (U) {
    page = {level: 3, levels: LEVELS, progress: [0, 0, 0, {unlocked: U}]};
    var open = [], i;
    for (i = 0; i < U; i++) {
        if (scale.indexOf(LEVELS[3].cards[i][2]) >= 0) open.push(LEVELS[3].cards[i][2]);
    }
    var bad = [], leaps = 0, chromas = 0;
    for (var n = 0; n < 500; n++) {
        var k = Math.floor(Math.random() * U);
        var q = melody(k);
        var notes = q.semis, c = notes.map(cls);
        var check = function (ok, why) { if (!ok) bad.push(why + " " + JSON.stringify(notes)); };
        check([0, 4, 7].indexOf(c[0]) >= 0 && [0, 4, 7].indexOf(c[4]) >= 0, "ends");
        check(c.indexOf(LEVELS[3].cards[k][2]) >= 0, "card asked");
        var chroma = 0, leap = false;
        for (i = 0; i < 5; i++) {
            if (i > 0 && i < 4 && scale.indexOf(c[i]) < 0) {
                chroma++;
                check(scale.indexOf(c[i + 1]) >= 0, "unresolved");
            }
            if (scale.indexOf(c[i]) >= 0) check(open.indexOf(c[i]) >= 0, "no open card");
            if (i > 0 && Math.abs(notes[i] - notes[i - 1]) >= 3) leap = true;
        }
        check(scale.indexOf(c[0]) >= 0, "a chromatic first");
        check(chroma <= 2, "chromatics");
        chromas += chroma;
        if (leap) leaps++;
        check(U < 6 || leap, "no leap");
        check(Math.abs(notes[1] - notes[0]) <= 9, "a leap over a sixth");
        check(q.events.length === 5 && q.events[4][0] === 2.2, "events");
    }
    seen[U] = {broken: bad.slice(0, 3), count: bad.length, leaps: leaps, chromas: chromas};
});"""

RHYTHM_RULES = """[3, 8].forEach(function (U) {
    page = {level: 4, levels: LEVELS, progress: [0, 0, 0, 0, {unlocked: U}]};
    var bad = [], tempos = {}, rests = 0;
    for (var n = 0; n < 500; n++) {
        var k = Math.floor(Math.random() * U);
        var q = rhythm(k);
        var b = q.beats;
        var check = function (ok, why) { if (!ok) bad.push(why + " " + JSON.stringify(b)); };
        check(!isRest(cards[b[0]]), "the first beat is a rest");
        var howMany = 0, i;
        for (i = 0; i < 4; i++) {
            if (isRest(cards[b[i]])) howMany++;
            check(b[i] >= 0 && b[i] < U, "a locked card");
        }
        check(howMany <= 1, "two rests");
        if (howMany) rests++;
        check(b.indexOf(k) >= 0, "card asked");
        var alike = (b[2] === b[1] && b[1] === b[0]) || (b[3] === b[2] && b[2] === b[1]);
        check(!alike, "three beats alike");
        var bpm = Math.round(60 / q.beatLen);
        check([72, 80, 88].indexOf(bpm) >= 0, "tempo");
        tempos[bpm] = (tempos[bpm] || 0) + 1;
        var clicks = 0, plucks = 0, want = 0;
        b.forEach(function (c) { want += cards[c][2].length; });
        q.events.forEach(function (e) {
            if (e[1] === 96) { clicks++; check(e[3] <= 0.3, "a loud click"); }
            else { plucks++; check(e[0] >= q.barAt, "a pluck before the bar"); }
        });
        check(clicks === 8 && plucks === want, "clicks " + clicks + " plucks " + plucks);
    }
    seen[U] = {broken: bad.slice(0, 3), count: bad.length, rests: rests, tempos: tempos};
});"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's JavaScript")
def test_every_melody_the_ear_page_makes_keeps_the_rules_of_the_design():
    setup = (
        "var seen = {}, page;\n"
        "function cls(x) { return ((x % 12) + 12) % 12 }\n"
        "var LEVELS = "
        + json.dumps(table("OctaveEarPage.qml", "levels"), ensure_ascii=False)
        + ";\n"
        "var scale = [0, 2, 4, 5, 7, 9, 11];\n"
    )
    out = under_node(
        "OctaveEarPage.qml",
        (
            "melody",
            "cls",
            "classes",
            "put",
            "resolveTo",
            "canResolve",
            "resolve",
            "smoothest",
            "walk",
            "shuffle",
        ),
        setup,
        MELODY_RULES,
    )

    broken = json.loads(out)
    assert sorted(broken) == ["12", "3", "4", "6"]
    assert {cards: found["count"] for cards, found in broken.items()} == {
        "3": 0,
        "4": 0,
        "6": 0,
        "12": 0,
    }, broken
    # The loop is not empty: with six cards or more open a step is two semitones
    # at most, so every leap of three or more is a leap in truth, and it comes up;
    # chromatics come up from twelve. Below six cards a step is three semitones
    # or more, so the count there says nothing.
    assert broken["6"]["leaps"] > 100 and broken["12"]["leaps"] > 100, broken
    assert broken["12"]["chromas"] > 10, broken


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's JavaScript")
def test_every_bar_the_ear_page_makes_keeps_the_rules_of_the_design():
    setup = (
        "var seen = {}, page;\n"
        "function isRest(card) { return card[2].length === 0 || card[2][0] > 0 }\n"
        "var LEVELS = "
        + json.dumps(table("OctaveEarPage.qml", "levels"), ensure_ascii=False)
        + ";\n"
        "var cards = LEVELS[4].cards;\n"
    )
    out = under_node("OctaveEarPage.qml", ("rhythm", "isRest"), setup, RHYTHM_RULES)

    bars = json.loads(out)
    assert sorted(bars) == ["3", "8"]
    for cards_open, found in bars.items():
        assert found["count"] == 0, (cards_open, found["broken"])
        assert found["rests"] > 50 and sorted(found["tempos"]) == ["72", "80", "88"], (
            cards_open,
            "rests come up, and all three tempi",
        )
