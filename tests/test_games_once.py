"""The games' helper and the stand-ins it runs with (docs/research/plays/games.md
sections 4, 5 and 12).

The pen is not here and `pengame` is built by another worker, so the helper runs
on this Mac the way the hook runs it on the pen: `games_once.sh <verb>` with the
body in `$WORK/<verb>.in`, and its tools from the environment as section 5 says
(`GAME`, `APLAY`, `WORK`, `GAMES_DB`). `GAME` is `tests/fixtures/pengame.sh`, a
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
STUB = ROOT / "tests" / "fixtures" / "pengame.sh"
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
    assert words == ["words", "start", "end"], "what it was told, then that it ran and ended"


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
    assert words == ["words", "start", "term", "end"]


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


# The helper.


APLAY_STANDIN = r"""#!{sh}
# aplay for the test: eats what it is given; notes SIGTERM, with the clock the
# stub engine logs with, and goes. Shell and not Python, so that it is ready
# for the signal soon after it starts, and it says when it is: a test waits
# for that before it stops the round, as the helper would find a real aplay.
clock() { sqlite3 :memory: "select cast((julianday('now') - 2440587.5) * 86400000 as integer)"; }
trap 'echo "term aplay $$ $(clock)" >>"$PENGAME_STUB_LOG"; exit 0' TERM
[ -z "${PENGAME_STUB_LOG:-}" ] || echo "ready aplay $$ $(clock)" >>"$PENGAME_STUB_LOG"
while read -r line; do :; done
"""

A_ROUND = {"id": "lanes-ode-normal", "latency": 150, "hint": "full"}


class Games:
    """The helper, run the way the hook runs it: the body in its file, the answer on stdout."""

    def __init__(self, env: dict[str, str], home: Path):
        self.env, self.home = env, home
        self.work = home / "work"
        self.log = home / "stub.log"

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
        deadline = time.monotonic() + timeout
        while True:
            state = self.state(name)
            if state and until(state):
                return state
            assert time.monotonic() < deadline, (name, state)
            time.sleep(0.05)

    def pids(self) -> dict[str, int]:
        """What runs, by role as the helper files it: g the engine, a aplay, w its shell."""
        try:
            lines = (self.work / "game.pid").read_text().splitlines()
        except OSError:
            return {}
        return {role: int(pid) for role, pid in (line.split() for line in lines if line.strip())}

    def wait_gone(self, timeout: float = 6.0) -> bool:
        """Once the pid file is gone and nothing it named is alive."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            pids = self.pids()
            if not pids and not self.running():
                return True
            time.sleep(0.05)
        return False

    def alive(self, pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    def running(self) -> list[str]:
        """The processes of this test's own stand-ins and work directory, from ps."""
        out = subprocess.run(["ps", "-axo", "pid=,args="], capture_output=True, text=True)
        return [
            line
            for line in out.stdout.splitlines()
            if str(self.home) in line and " -axo" not in line
        ]

    def words(self) -> list[str]:
        """What the stand-in engine was told, a line each: "run …", "calib …"."""
        return [" ".join(line.split()[1:]) for line in self.read_log() if line.startswith("words ")]

    def events(self) -> list[tuple[str, str, int]]:
        """(start | term | end, aplay | engine, ms) for every line the stand-ins logged."""
        out = []
        for line in self.read_log():
            parts = line.split()
            if parts[0] in ("words", "ready"):
                continue
            if parts[1] == "aplay":
                out.append((parts[0], "aplay", int(parts[3])))
            else:
                out.append((parts[0], "engine", int(parts[2])))
        return out

    def wait_ready(self, timeout: float = 3.0) -> None:
        """Once the speaker's stand-in has its handler for the signal in place."""
        deadline = time.monotonic() + timeout
        while True:
            if any(line.startswith("ready aplay") for line in self.read_log()):
                return
            assert time.monotonic() < deadline, "aplay never said it was ready"
            time.sleep(0.01)

    def read_log(self) -> list[str]:
        try:
            return self.log.read_text().splitlines()
        except OSError:
            return []


@pytest.fixture
def games(tmp_path) -> Games:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "pengame").write_text(f'#!/bin/sh\nexec "{shell()}" "{STUB}" "$@"\n')
    (bin_dir / "aplay").write_text(APLAY_STANDIN.replace("{sh}", shell()))
    for name in ("pengame", "aplay"):
        (bin_dir / name).chmod(0o755)
    return Games(
        {
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "GAME": str(bin_dir / "pengame"),
            "APLAY": str(bin_dir / "aplay"),
            "WORK": str(tmp_path / "work"),
            "GAMES_DB": str(tmp_path / "games" / "games.db"),
            "PENGAME_STUB_LOG": str(tmp_path / "stub.log"),
        },
        tmp_path,
    )


def test_the_helper_is_posix_shell_and_the_dispatcher_hands_it_its_verbs():
    text = HELPER.read_text(encoding="utf-8")

    for parser in ("/bin/sh", shutil.which("dash"), shutil.which("busybox")):
        if parser:
            subprocess.run([parser, "-n", str(HELPER)], check=True)
    assert not re.search(r"^\s*local\s", text, re.M), "busybox ash has no local"
    assert not re.search(r"^\s*\w+=\(", text, re.M), "busybox ash has no arrays"
    assert "$'" not in text
    assert "killall" not in text, "a round is stopped by its pids"
    assert len(text.encode()) < USB_LIMIT
    assert os.access(HELPER, os.X_OK), "the dispatcher execs it"

    dispatcher = (UNIFIED / "pen_cmd.sh").read_text(encoding="utf-8")
    subprocess.run(["sh", "-n", str(UNIFIED / "pen_cmd.sh")], check=True)
    line = 'game-*) exec "$UNIFIED/games_once.sh" "$verb" ;;'
    assert line in dispatcher
    # among the plays' lines, which are alphabetical, it stands after dict and before octave
    assert (
        dispatcher.index("dict-*) exec")
        < dispatcher.index(line)
        < dispatcher.index("octave-*) exec")
    )
    default_case = dispatcher.index("\n    *)\n") + 1
    assert dispatcher.index(line) < default_case, "the default case comes last"
    assert "game-start | game-stop | game-calib | game-db" in dispatcher


def test_a_round_starts_at_once_with_the_engine_into_the_speaker(games):
    started = time.monotonic()
    answer = games.run("game-start", A_ROUND)

    assert answer["ok"] is True and isinstance(answer["t0"], int)
    assert time.monotonic() - started < 3, "the answer does not wait for the sound"
    assert set(games.pids()) == {"g", "a", "w"}, (
        "the engine, the speaker and the shell that holds them"
    )
    first = games.wait_state("game", lambda s: s["phase"] == "countin")
    assert first["ended"] == ""
    games.wait_ready()
    score = UNIFIED / "games" / "scores" / "lanes-ode-normal.json"
    assert games.words() == [
        f"run score={score} latency=150 o={games.work / 'game.json'} grab=1 keys=/dev/input/event2"
    ]

    assert games.run("game-stop") == {"ok": True}

    assert games.pids() == {} and games.running() == [], "nothing of the round runs"
    events = games.events()
    aplay = next(ms for what, who, ms in events if (what, who) == ("term", "aplay"))
    engine = next(ms for what, who, ms in events if (what, who) == ("term", "engine"))
    assert aplay <= engine, "aplay first, then the engine"
    assert games.state("game")["ended"] == "quit"


def test_while_a_round_runs_a_second_start_is_busy_and_a_calibration_takes_its_place(games):
    assert games.run("game-start", A_ROUND)["ok"] is True
    games.wait_state("game", lambda s: s["seq"] >= 1)
    engine = games.pids()["g"]

    assert games.run("game-start", A_ROUND) == {"ok": False, "error": "busy"}
    assert games.pids()["g"] == engine, "one round, not two"

    assert games.run("game-calib", {"bpm": 100, "seconds": 10}) == {"ok": True}

    assert not games.alive(engine), "the round gave way to the click"
    assert games.state("game-calib") == {"ok": True, "done": False}
    assert set(games.pids()) == {"g", "a", "w"}
    assert games.words()[-1].startswith(
        f"calib bpm=100 seconds=10 latency=150 o={games.work / 'game-calib.json'} grab=1 keys="
    )
    assert games.run("game-start", A_ROUND) == {"ok": False, "error": "busy"}
    assert games.run("game-stop") == {"ok": True}
    assert games.pids() == {} and games.running() == []


def test_a_round_that_ends_by_itself_leaves_nothing_running(games):
    games.env["PENGAME_STUB_FAST"] = "1"

    assert games.run("game-start", {"id": "lanes-twinkle-normal"})["ok"] is True
    last = games.wait_state("game", lambda s: s["ended"] == "ok", timeout=10.0)

    assert last["grade"] in "SABCD" and last["phase"] == "done"
    assert games.wait_gone()
    assert games.running() == [] and games.state("game-calib") is None


@pytest.mark.parametrize(
    "body,error",
    [
        ({"id": "lanes-nosuchsong-normal"}, "no_score"),
        ({"id": "index"}, "no_score"),
        ({"id": "../scores/lanes-twinkle-normal"}, "bad_id"),
        ({"id": "/etc/passwd"}, "bad_id"),
        ({"id": "Lanes-Twinkle"}, "bad_id"),
        ({"id": "lanes twinkle"}, "bad_id"),
        ({"id": "a" * 41}, "bad_id"),
        ({}, "bad_id"),
        (None, "bad_body"),
        ("not json", "bad_body"),
        ({"id": "lanes-twinkle-normal", "latency": "soon"}, "bad_latency"),
        ({"id": "lanes-twinkle-normal", "latency": 601}, "bad_latency"),
        ({"id": "lanes-twinkle-normal", "latency": -301}, "bad_latency"),
        ({"id": "lanes-twinkle-normal", "latency": 1.5}, "bad_latency"),
        ({"id": "lanes-twinkle-normal", "hint": "loud"}, "bad_hint"),
    ],
)
def test_a_start_the_pen_could_not_honour_is_refused_and_starts_nothing(games, body, error):
    assert games.run("game-start", body) == {"ok": False, "error": error}
    assert games.pids() == {} and games.running() == [] and games.state("game") is None


def test_the_db_keeps_the_best_results_and_the_latency_and_answers_null_for_a_missing_key(games):
    saved = {
        "latency": 120,
        "hint": "ears",
        "last:lanes": "lanes-twinkle-normal",
        "best:lanes-twinkle-normal": {"grade": "A", "score": 1234, "combo": 17},
    }

    assert games.run("game-db", {"set": saved}) == {"ok": True, "values": saved}
    assert games.run("game-db", {"set": {"last:echo": "copycat-chop-2"}}) == {
        "ok": True,
        "values": {"last:echo": "copycat-chop-2"},
    }

    got = games.run(
        "game-db",
        {
            "get": [
                "latency",
                "hint",
                "last:lanes",
                "last:echo",
                "best:lanes-twinkle-normal",
                "best:lanes-none-easy",
            ]
        },
    )

    assert got == {
        "ok": True,
        "values": {
            **saved,
            "last:echo": "copycat-chop-2",
            "best:lanes-none-easy": None,
        },
    }
    assert games.run("game-db", {"get": []}) == {"ok": True, "values": {}}


@pytest.mark.parametrize(
    "body,error",
    [
        ({"set": {"latency": "soon"}}, "bad_latency"),
        ({"set": {"latency": 999}}, "bad_latency"),
        ({"set": {"hint": "loud"}}, "bad_hint"),
        ({"set": {"hint": None}}, "bad_hint"),
        ({"set": {"last:lanes": "Twinkle"}}, "bad_last"),
        ({"set": {"last:lanes": ""}}, "bad_last"),
        ({"set": {"last:lanes": 7}}, "bad_last"),
        ({"set": {"last:1": "lanes-twinkle-normal"}}, "bad_key"),
        ({"set": {"best:lanes-twinkle-normal": "A"}}, "bad_best"),
        ({"set": {"best:lanes_twinkle": None}}, "bad_key"),
        ({"set": {"nothing": 1}}, "bad_key"),
        ({"set": {"best:lanes-x-easy": {"notes": "0" * 6001}}}, "too_big"),
        ({"get": {"latency": 1}}, "bad_body"),
        ({"get": ["nope"]}, "bad_key"),
        ("not json", "bad_body"),
        (None, "bad_body"),
    ],
)
def test_the_db_refuses_what_its_pages_never_send(games, body, error):
    assert games.run("game-db", body) == {"ok": False, "error": error}
    assert games.run("game-db", {"get": ["latency"]}) == {"ok": True, "values": {"latency": None}}


def test_a_calibration_clicks_and_answers_in_its_state_with_the_latency_in_the_database(games):
    games.env["PENGAME_STUB_FAST"] = "1"
    games.run("game-db", {"set": {"latency": 95}})

    started = time.monotonic()
    assert games.run("game-calib", {"bpm": 100, "seconds": 10}) == {"ok": True}

    assert time.monotonic() - started < 3
    assert games.state("game-calib") == {"ok": True, "done": False}
    done = games.wait_state("game-calib", lambda s: s.get("done") is True, timeout=10.0)
    assert done == {"ok": True, "done": True, "n": 15, "mean": -23, "sd": 41}
    assert games.words() == [
        f"calib bpm=100 seconds=10 latency=95 o={games.work / 'game-calib.json'} "
        "grab=1 keys=/dev/input/event2"
    ]
    assert games.wait_gone() and games.running() == []


@pytest.mark.parametrize(
    "body,error",
    [
        ({"bpm": 300}, "bad_bpm"),
        ({"bpm": "fast"}, "bad_bpm"),
        ({"seconds": 99}, "bad_seconds"),
        ({"seconds": 0}, "bad_seconds"),
        ({"latency": "soon"}, "bad_latency"),
        ("not json", "bad_body"),
        (None, "bad_body"),
    ],
)
def test_a_calibration_the_pen_could_not_honour_is_refused_and_starts_nothing(games, body, error):
    assert games.run("game-calib", body) == {"ok": False, "error": error}
    assert games.pids() == {} and games.running() == [] and games.state("game-calib") is None


def test_an_engine_that_cannot_start_is_said_at_once(games):
    """The real engine exits 2 and writes nothing when it cannot open the key
    device (measured on its host build, where there is none): the helper says
    so, and a page is not left waiting for a line that never comes."""
    gone = Path(games.env["GAME"]).parent / "gone"
    gone.write_text("#!/bin/sh\nexit 2\n")
    gone.chmod(0o755)
    games.env["GAME"] = str(gone)

    assert games.run("game-start", A_ROUND) == {"ok": False, "error": "no_engine"}
    assert games.run("game-calib", {"seconds": 10}) == {"ok": False, "error": "no_engine"}
    assert games.pids() == {} and games.running() == []
    assert games.state("game") is None and games.state("game-calib") is None


def test_stopping_what_does_not_run_is_fine_and_an_unknown_verb_is_refused(games):
    assert games.run("game-stop") == {"ok": True}
    assert games.run("game-stop", {"what": "all"}) == {"ok": True}
    assert games.run("game-tune") == {"ok": False, "error": "bad_verb"}
