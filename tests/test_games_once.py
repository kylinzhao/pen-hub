"""The games' helper and the stand-ins it runs with (docs/research/plays/games.md
sections 4, 5 and 12).

The pen is not here and `pengame` is built by another worker, so the helper runs
on this Mac the way the hook runs it on the pen: `games_once.sh <verb>` with the
body in `$WORK/<verb>.in`, and its tools from the environment as section 5 says
(`GAME`, `APLAY`, `WORK`, `GAMES_DB`). `GAME` is `tests/fixtures/pengame`, a
stand-in that reads a score and writes the engine's state from the real clock;
`APLAY` is one that eats. The stand-in is checked here against section 4 first:
a test of the helper that reads its state is only as good as the state.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
HELPER = UNIFIED / "games_once.sh"
STUB = ROOT / "tests" / "fixtures" / "pengame"
USB_LIMIT = 49152  # tools/pen_batch.sh MAX_USB_BYTES
ES6 = re.compile(r"\b(?:let|const)\s+\w|\)\s*=>|\b=>\s*\{|`[^`]*`")

# A score of section 3 with eight judged notes, one a beat, after a count-in of four.
TINY = {
    "v": 1,
    "id": "tiny",
    "kind": "lanes",
    "name": "t",
    "bpm": 120,
    "bpb": 4,
    "countin": 4,
    "len": 8,
    "notes": [[b, 1, b % 2, 60 + b, 0.9, 3, 13] for b in range(8)],
    "phases": [[0, "countin"], [4, "play"], [12, "done"]],
}
STATE_FIELDS = {
    "seq",
    "t",
    "w",
    "phase",
    "notes",
    "combo",
    "max_combo",
    "score",
    "mult",
    "perfect",
    "good",
    "miss",
    "early",
    "late",
    "last",
    "hits",
    "x",
    "ended",
    "total",
}


def shell() -> str:
    """dash when it is there: closer to the pen's busybox ash than bash is."""
    return shutil.which("dash") or "/bin/sh"


def grade_of(acc: float) -> str:
    return (
        "S"
        if acc >= 0.95
        else "A"
        if acc >= 0.90
        else "B"
        if acc >= 0.80
        else "C"
        if acc >= 0.65
        else "D"
    )


class Engine:
    """The stand-in, started the way the helper starts it and left to run."""

    def __init__(self, tmp_path: Path, **more: str):
        self.work = tmp_path / "work"
        self.work.mkdir(exist_ok=True)
        self.score = self.work / "tiny.json"
        self.score.write_text(json.dumps(TINY), encoding="utf-8")
        self.state = self.work / "game.json"
        self.log = self.work / "stub.log"
        self.env = {
            **os.environ,
            "PENGAME_STUB_LOG": str(self.log),
            "PENGAME_STUB_FAST": "1",
            **more,
        }

    def start(self, *words: str) -> subprocess.Popen:
        return subprocess.Popen(
            [shell(), str(STUB), *words],
            env=self.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )

    def run(self, *words: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            [shell(), str(STUB), *words],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=30,
            check=check,
        )

    def read(self, path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))

    def first_state(self, process: subprocess.Popen, path: Path) -> dict:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if path.exists():
                try:
                    return self.read(path)
                except (OSError, ValueError):
                    pass
            time.sleep(0.01)
        pytest.fail(f"{path.name} was never written: {process.communicate(timeout=5)}")


# The stand-in engine.


def test_the_stand_in_is_posix_shell_and_small_enough_for_the_cable():
    text = STUB.read_text(encoding="utf-8")

    for parser in ("/bin/sh", shutil.which("dash"), shutil.which("busybox")):
        if parser:
            subprocess.run([parser, "-n", str(STUB)], check=True)
    assert not re.search(r"^\s*local\s", text, re.M), "busybox ash has no local"
    assert not re.search(r"^\s*\w+=\(", text, re.M), "busybox ash has no arrays"
    assert "$'" not in text
    assert len(text.encode()) < USB_LIMIT
    assert os.access(STUB, os.X_OK), "the helper execs it by its name"


def test_the_stand_in_says_what_it_is_and_refuses_what_is_not_a_score(tmp_path):
    engine = Engine(tmp_path)

    assert engine.run("health").stdout.strip() == '{"ok":true,"pengame":"stub-0.1"}'
    assert engine.run("run", "score=/nowhere.json", check=False).returncode == 2
    bad = engine.work / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert engine.run("run", f"score={bad}", check=False).returncode == 2


def test_a_run_writes_the_engine_s_state_and_ends_ok(tmp_path):
    engine = Engine(tmp_path)

    done = engine.run("run", f"score={engine.score}", f"o={engine.state}")

    assert done.returncode == 0, done.stderr
    state = engine.read(engine.state)
    assert STATE_FIELDS | {"acc", "grade"} <= set(state), "the fields of section 4"
    assert (state["phase"], state["ended"], state["total"]) == ("done", "ok", 8)
    # One digit a judged note, in the score's order; the counts say the same.
    assert len(state["notes"]) == state["total"] == 8
    assert set(state["notes"]) <= {"1", "2", "3"}
    assert state["perfect"] + state["good"] + state["miss"] == state["total"]
    assert state["notes"].count("1") == state["perfect"]
    assert state["notes"].count("2") == state["good"]
    assert state["notes"].count("3") == state["miss"]
    assert state["perfect"] > 0 and state["good"] > 0 and state["miss"] > 0, "a mix of verdicts"
    assert state["max_combo"] >= state["combo"] >= 0
    assert state["score"] > 0 and 1 <= state["mult"] <= 4
    assert state["early"] + state["late"] == state["perfect"] + state["good"]
    assert 0 < len(state["hits"]) <= 12
    # acc is (perfect + good / 2) / total, and the grade follows it.
    acc = (state["perfect"] + state["good"] / 2) / state["total"]
    assert abs(state["acc"] - acc) < 0.002
    assert state["grade"] == grade_of(acc)
    assert state["last"]["i"] == 7 and state["last"]["j"] == int(state["notes"][7])
    # The log says it started and ended, and it wrote the last state when it ended.
    words = [line.split()[0] for line in engine.log.read_text().splitlines()]
    assert words == ["start", "end"]


def test_a_run_stopped_with_sigterm_ends_as_quit(tmp_path):
    engine = Engine(tmp_path)
    engine.env.pop("PENGAME_STUB_FAST")
    out = tmp_path / "slow.json"

    process = engine.start("run", f"score={engine.score}", f"o={out}")
    first = engine.first_state(process, out)
    assert first["phase"] == "countin" and first["ended"] == "" and first["t"] >= 0
    assert first["notes"] == "0" * 8, "open until a verdict"
    process.terminate()
    process.wait(timeout=5)

    assert process.returncode == 0, process.stderr.read()
    last = engine.read(out)
    assert last["ended"] == "quit" and "acc" in last and "grade" in last
    words = [line.split()[0] for line in engine.log.read_text().splitlines()]
    assert words == ["start", "term", "end"]


def test_a_miss_ends_a_run_as_a_crash_when_the_score_does(tmp_path):
    engine = Engine(tmp_path, PENGAME_STUB_END="crash", PENGAME_STUB_SCRIPT="1,1,3")

    engine.run("run", f"score={engine.score}", f"o={engine.state}")

    state = engine.read(engine.state)
    assert state["ended"] == "crash", "the run is over where it crashed"
    assert state["notes"] == "11300000", "the first miss ends it; the rest stay open"
    assert state["miss"] == 1 and state["combo"] == 0


def test_the_state_s_t_counts_the_count_in_or_not_as_the_stub_is_told(tmp_path):
    for told, sign in (("abs", 1), ("rel", -1)):
        engine = Engine(tmp_path, PENGAME_STUB_T=told)
        out = tmp_path / f"{told}.json"

        process = engine.start("run", f"score={engine.score}", f"o={out}")
        first = engine.first_state(process, out)
        process.kill()
        process.wait(timeout=5)

        assert first["phase"] == "countin"
        assert sign * first["t"] >= 0 and abs(first["t"]) < 4, told


def test_calib_answers_done_and_its_counts(tmp_path):
    engine = Engine(tmp_path)

    done = engine.run("calib", "bpm=100", "seconds=10", "latency=150", f"o={engine.state}")

    assert done.returncode == 0, done.stderr
    assert engine.read(engine.state) == {"ok": True, "done": True, "n": 15, "mean": -23, "sd": 41}


def test_a_calibration_stopped_before_its_end_never_says_done(tmp_path):
    engine = Engine(tmp_path, PENGAME_STUB_CALIB="19,31,52")
    engine.env.pop("PENGAME_STUB_FAST")
    out = tmp_path / "calib.json"

    process = engine.start("calib", "seconds=10", f"o={out}")
    first = engine.first_state(process, out)
    process.terminate()
    process.wait(timeout=5)

    assert first == {"ok": True, "done": False}
    assert process.returncode == 0
    assert engine.read(out) == first, "a calibration cut short has no result"
