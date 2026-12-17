"""听写 on the pen: `pen-unified/dict_once.sh`.

The helper runs here the way it runs on the pen, under `sh`, with every tool it
calls and every path it writes taken from the environment. The factory dictionary
and the stock app's database are built with sqlite3 in the shapes the pen has them
(`en_zh_dict(ID, text, content)`, `history_table`). A small HTTP server of Python's
own stands in for the hub's routes for the pen and writes down what it was asked;
date answers from a knob when a test needs two rounds in one second; vibewandd is a
reading that lasts until the test lets it end, so a test can stand inside a sound.
What is checked is what the hook reads back and what is left on the pen.

The stubs are written once a session and run once before any test uses them: on a
Mac with endpoint security the first run of a new program waits for the scan.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from tests.test_unified import UNIFIED

HELPER = UNIFIED / "dict_once.sh"
DISPATCHER = UNIFIED / "pen_cmd.sh"
SQLITE = shutil.which("sqlite3") or "sqlite3"
TOKEN = "the-token"
# The frame's keys, in the order the helper writes them (dictation.md §5).
FRAME = [
    "ok",
    "sid",
    "phase",
    "paused",
    "round",
    "pos",
    "count",
    "of",
    "mode",
    "gap",
    "source",
    "scope",
    "text",
    "zh",
    "hinted",
    "hint",
    "right",
    "wrong",
    "hinted_n",
    "stale",
]
SID = r"[0-9]{8}T[0-9]{6}-[0-9]+-[0-9a-f]{4}"
MOMENT = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
BEFORE_MIDNIGHT = "2026-12-15 23:59:00"
AFTER_MIDNIGHT = "2026-12-16 00:01:00"
BOOK = "wb-0123456789ab"
OTHER = "wb-000000000002"
ROUND_MAX = 200  # words in a round, as the helper caps it
WARM = '[ -n "${STUB_WARM:-}" ] && exit 0\n'


def stubs_for(curl: str) -> dict[str, str]:
    return {
        # curl is the real one, with its arguments written down first.
        "curl": WARM + f'echo "curl $*" >>"$STUB_DIR/curl.log"\nexec {curl} "$@"\n',
        # Two rounds in one second need one clock: the stamp comes from a knob.
        "date": WARM
        + """case "$1" in
    +%Y%m%dT%H%M%S) [ ! -f "$STUB_DIR/stamp" ] || { cat "$STUB_DIR/stamp"; exit 0; } ;;
esac
exec /bin/date "$@"
""",
        # aplay reads the sound as it arrives and says how many bytes came.
        "aplay": WARM
        + """echo "aplay $*" >>"$STUB_DIR/aplay.log"
bytes=$(wc -c | tr -d ' ')
echo "aplay end $bytes" >>"$STUB_DIR/aplay.log"
""",
        # The pen's own voice: a reading that lasts until the test lets it end
        # (the file release.<n> of that reading), so a test can stand inside a sound.
        "vibewandd": WARM
        + """n=$(cat "$STUB_DIR/tts.n" 2>/dev/null)
case "$n" in ''|*[!0-9]*) n=0 ;; esac
n=$((n + 1))
echo "$n" >"$STUB_DIR/tts.n"
echo "tts $*" >>"$STUB_DIR/tts.log"
i=0
while [ ! -f "$STUB_DIR/release.$n" ] && [ "$i" -lt 500 ]; do
    sleep 0.02
    i=$((i + 1))
done
echo "tts end" >>"$STUB_DIR/tts.log"
""",
        # What the real one does to these stubs: the sound that is playing ends.
        "stop_speech": WARM
        + """echo stop >>"$STUB_DIR/stops.log"
n=$(cat "$STUB_DIR/tts.n" 2>/dev/null)
case "$n" in ''|*[!0-9]*) n=0 ;; esac
i=1
while [ "$i" -le "$n" ]; do
    : >"$STUB_DIR/release.$i"
    i=$((i + 1))
done
""",
    }


@pytest.fixture(scope="session")
def stubs(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("dict-stubs")
    for name, body in stubs_for(shutil.which("curl") or "curl").items():
        path = root / name
        path.write_text(f"#!/bin/sh\n{body}", encoding="utf-8")
        path.chmod(0o755)
        subprocess.run([str(path)], env={**os.environ, "STUB_WARM": "1"}, check=True, timeout=60)
    return root


class Hub(BaseHTTPRequestHandler):
    """The hub as far as the helper can tell: its routes for the pen, the marks it
    has, and what it was asked. A route in `fail` answers with that status, or
    puts the phone down when the status is 0; one in `slow` waits first; one in
    `raw` answers 200 with something that is not JSON."""

    words: list[dict] = []
    books: list[dict] = []
    have: set[str] = set()
    pass_over: set[str] = set()
    fail: dict[str, int] = {}
    slow: dict[str, float] = {}
    raw: set[str] = set()
    asked: list[tuple] = []

    def log_message(self, format: str, *args: object) -> None:
        pass

    def reply(self, status: int, payload: object, text: bytes | None = None) -> None:
        body = text if text is not None else json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def trouble(self, path: str) -> bool:
        if path in Hub.slow:
            time.sleep(Hub.slow[path])
        status = Hub.fail.get(path)
        if status == 0:
            self.close_connection = True
            return False
        if status:
            self.reply(status, {"error": "hub"})
            return False
        return True

    def do_GET(self) -> None:
        url = urlparse(self.path)
        query = parse_qs(url.query)
        Hub.asked.append(("GET", url.path, query, self.headers.get("Authorization"), None))
        if not self.trouble(url.path):
            return
        if url.path == "/healthz":
            payload: object = {"ok": True}
        elif url.path == "/api/words":
            payload = {
                "words": Hub.words,
                "total": len(Hub.words),
                "limit": int(query.get("limit", ["50"])[0]),
                "offset": 0,
            }
        elif url.path == "/api/pen/wordbooks":
            payload = {
                "ok": True,
                "books": [
                    {key: book[key] for key in ("id", "name", "updated", "count")}
                    for book in Hub.books
                ],
            }
        elif url.path.startswith("/api/pen/wordbooks/"):
            found = next(
                (b for b in Hub.books if url.path == f"/api/pen/wordbooks/{b['id']}"), None
            )
            if found is None:
                self.reply(404, {"error": "not_found"})
                return
            payload = {"ok": True, "book": found}
        else:
            self.reply(404, {"error": "not_found"})
            return
        self.reply(200, payload)

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        url = urlparse(self.path)
        payload = json.loads(body) if body else None
        Hub.asked.append(("POST", url.path, {}, self.headers.get("Authorization"), payload))
        if not self.trouble(url.path):
            return
        if url.path == "/api/v3/plan/tts/unidirectional":
            # Two lines of sound, the way the plan streams them.
            # Three bytes a line: their base64 joins without a padding in the middle.
            sound = base64.b64encode(b"\x01\x02\x03")
            self.reply(200, None, (b'{"code":0,"data":"' + sound + b'"}\n') * 2)
            return
        if url.path != "/api/pen/dictation/results":
            self.reply(404, {"error": "not_found"})
            return
        if url.path in Hub.raw:
            self.reply(200, None, b"not json at all")
            return
        taken, rejected = [], []
        for line in payload["marks"]:
            verdict = Hub.verdict(line)
            if verdict is None:
                continue
            if verdict:
                rejected.append({"id": line.get("id"), "error": verdict})
            else:
                taken.append(line["id"])
                Hub.have.add(line["id"])
        self.reply(200, {"ok": True, "taken": taken, "rejected": rejected})

    @staticmethod
    def verdict(line: dict) -> str | None:
        """ "" when the line is taken (a line the hub has is taken again), the reason
        when it is refused, and None when the hub says nothing of it. The rules are
        the hub's (dictation.py, `_one`), as far as these tests need them."""
        if line.get("id") in Hub.pass_over:
            return None
        source = line.get("source")
        if source not in ("words", "wrong") and source[5:] not in {b["id"] for b in Hub.books}:
            return 'needs "source" to be "words", "wrong" or "book:<id>" of a word book the hub has'
        if not isinstance(line.get("text"), str) or not 0 < len(line["text"]) <= 40:
            return 'has a "text" longer than 40 characters'
        return ""


@pytest.fixture
def hub():
    server = HTTPServer(("127.0.0.1", 0), Hub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Hub.words, Hub.books, Hub.have, Hub.pass_over = [], [], set(), set()
    Hub.fail, Hub.slow, Hub.raw, Hub.asked = {}, {}, set(), []
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


def sql(db: Path, script: str) -> None:
    subprocess.run([SQLITE, str(db)], input=script, text=True, check=True, capture_output=True)


def literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def content(word: str, short: str, senses: list[tuple[str, list[str]]]) -> str:
    """One entry of the factory dictionary as the pen has it: a JSON array whose
    first item holds the word, first_interpretation and usual[].values[] (dictation.md §0.2)."""
    return json.dumps(
        [
            {
                "word": word,
                "first_interpretation": short,
                "usual": [{"pos": pos, "values": values} for pos, values in senses],
            }
        ],
        ensure_ascii=False,
    )


# Every English headword the tests need: its short meaning (empty for about half
# of the pen's entries), and its senses.
DICTIONARY = [
    ("elephant", "象", [("n", ["大象"])]),
    ("Monday", "星期一", [("n", ["星期一"])]),  # in the dictionary with a capital only
    ("Polish", "波兰的", [("a", ["波兰的"])]),  # two heads that fold alike
    ("polish", "磨光", [("v", ["磨光"])]),
    ("aba", "", [("n", ["粗布"])]),
    ("ABA", "", [("n", ["美国仲裁协会"])]),
    ("ice cream", "", [("n", ["冰淇淋"])]),  # a phrase, and no short meaning
    ("apple", "", [("n", ["苹果", "苹果树"])]),
    ("living room", "", [("n", ["客厅"])]),
    ("tiger", "", [("n", ["老虎，老虎机；虎"])]),
    ("T-shirt", "", [("n", ["T恤"])]),
    ("quickly", "", [("adv", ["很快地，迅速地；立即"])]),
    ("put", "", [("v.&n.", ["放，放置"])]),
    ("sympathetic", "", [("adj", ["有同情心的，表示同情的"])]),
    ("archaeology", "", [("n", ["考古学是研究古代人类历史的学科"])]),
    ("lion", "", [("n", ["狮子"])]),
    ("zebra", "", [("n", ["斑马"])]),
    ("cat", "", [("n", ["猫"])]),
    ("dog", "", [("n", ["狗"])]),
    ("xylophone", "", [("n", ["木琴"])]),
]

CREATE_HISTORY = """create table history_table (
    id INTEGER PRIMARY KEY autoincrement, userId TEXT, display TEXT, content TEXT,
    description TEXT, createTime TEXT, lastModifyTime TEXT, extraIntParam1 INT,
    extraIntParam2 INT, extraIntParam3 INT, extraStrParam1 TEXT, extraStrParam2 TEXT,
    extraStrParam3 TEXT)"""


def description(
    display: str,
    translation: str | None = None,
    senses: list[tuple[str, list[str]]] | None = None,
    kind: str = "word",
    language: str = "en",
) -> str:
    """What the stock app keeps for a lookup (n1-lookup-storage.md §2). A scan that
    found nothing has its own text for translation and no data."""
    data = (
        [{"value": display, "content": [{"usual": [{"pos": p, "values": v} for p, v in senses]}]}]
        if senses
        else []
    )
    return json.dumps(
        {
            "origin": display,
            "language": language,
            "type": kind,
            "translation": display if translation is None else translation,
            "data": data,
        },
        ensure_ascii=False,
    )


# The pen's own lookups, as the factory app keeps them: the pen's way of writing a
# time, a fragment, a Chinese text and a sentence.
LOOKUPS = [
    ("apple", "2026-12-15 18:51:05", description("apple", "n. 苹果", [("n", ["苹果"])])),
    ("GHe", "2026-12-15 08:00:00", description("GHe")),  # a fragment: nothing comes back
    ("J4", "2026-12-15 07:00:00", description("J4")),
    ("monday", "2026-12-15 23:59:30", description("monday")),
    ("polish", "2026-12-12 12:00:00", description("polish")),
    ("苹果", "2026-12-14 09:00:00", description("苹果", "apple", kind="normalWord", language="zh")),
    ("How are you", "2026-12-14 09:30:00", description("How are you", "你好吗", kind="sentence")),
]
# What the sync makes of them: a word a line, oldest first.
LOCAL = [
    ("apple", "2026-12-15 18:51:05", "1", "n. 苹果"),
    ("GHe", "2026-12-15 08:00:00", "1", ""),
    ("J4", "2026-12-15 07:00:00", "1", ""),
    ("monday", "2026-12-15 23:59:30", "1", ""),
    ("polish", "2026-12-12 12:00:00", "1", ""),
    ("苹果", "2026-12-14 09:00:00", "1", "apple"),
]


def word(text: str, seen: str, times: int = 1, detail: str = "") -> dict:
    """A row of the hub's word book: its time carries the offset."""
    return {
        "id": f"history:{len(Hub.asked)}:{text}:{seen}",
        "text": text,
        "detail": detail,
        "first_seen": "2026-12-01T10:00:00+08:00",
        "last_seen": seen,
        "times": times,
    }


# The hub's list: the hub's way of writing a time, a word the pen has too, a word on
# either side of each bound, and two fragments (the hub's book holds failed scans).
WORDS = [
    word("elephant", "2026-12-15T10:00:00+08:00", 3, "n. 大象；象"),
    word("monday", "2026-12-15T18:51:05+08:00"),
    word("apple", "2026-12-15T09:00:00+08:00", 1, "n. 苹果"),
    word("tiger", "2026-12-13T23:30:00+08:00"),
    word("cat", "2026-12-14T08:00:00+08:00"),
    word("lion", "2026-12-09T23:30:00+08:00"),
    word("zebra", "2026-12-10T08:00:00+08:00"),
    word("dog", "2026-12-16T00:00:30+08:00"),
    word("GHe", "2026-12-15T08:00:00+08:00"),
    word("Tbarley", "2026-12-15T08:30:00+08:00"),
]


def book(ident: str, name: str, updated: str, entries: list[tuple[str, str]]) -> dict:
    return {
        "id": ident,
        "name": name,
        "updated": updated,
        "entries": [{"text": text, "hint": hint} for text, hint in entries],
        "count": len(entries),
    }


def mark_line(sid: str, place: int, text: str, **changes: object) -> str:
    """A line as the helper keeps a mark (dictation.md §2.5)."""
    line = {
        "id": f"{sid}-1-{place}",
        "at": "2026-12-16T21:41:12",
        "source": "words",
        "scope": "today",
        "mode": "zh",
        "gap": 10,
        "round": 1,
        "of": 10,
        "hint": False,
        "text": text,
        "ok": True,
    }
    return json.dumps(line | changes, ensure_ascii=False) + "\n"


class Pen:
    """The helper, the directories it writes and the knobs of its stubs."""

    def __init__(self, root: Path, stubs: Path, flock: str, hub: str) -> None:
        self.hub = hub
        self.dict = root / "dictation"
        self.work = root / "work"
        self.knobs = root / "knobs"
        self.knobs.mkdir()
        self.vw = root / "vibewand"
        self.vw.mkdir()
        (self.vw / "config.json").write_text("{}", encoding="utf-8")
        self.stock = root / "dictpen-DATA.db"
        self.factory = root / "dict.db"
        self.cloud = root / "cloud.env"
        self.sid = ""
        self.env = {
            "PATH": os.defpath,
            "STUB_DIR": str(self.knobs),
            "WORK": str(self.work),
            "DICT_DIR": str(self.dict),
            "VW_DIR": str(self.vw),
            "STOCK_DB": str(self.stock),
            "FACTORY_DICT": str(self.factory),
            "SQLITE3": SQLITE,
            "CURL": str(stubs / "curl"),
            "FLOCK": flock,
            "DATE": str(stubs / "date"),
            "OD": shutil.which("od") or "od",
            "APLAY": str(stubs / "aplay"),
            "TTS_BIN": str(stubs / "vibewandd"),
            "STOP_SPEECH": str(stubs / "stop_speech"),
            "PEN_SPEAK_WORK": str(root / "speak-work"),
            "PEN_HUB_CLOUD_ENV": str(self.cloud),
            "PEN_VOICE_FILE": str(root / "no-voice.json"),
            "PEN_VOICES_FILE": str(root / "no-voices.json"),
            "PLAN_TTS_URL": f"{hub}/api/v3/plan/tts/unidirectional",
            "SAY_GAP": "0.3",
            "NOW": BEFORE_MIDNIGHT,
        }

    # what the pen has

    def dictionary(self) -> None:
        rows = ",\n".join(
            f"({n}, {literal(word)}, {literal(content(word, short, senses))})"
            for n, (word, short, senses) in enumerate(DICTIONARY, 1)
        )
        sql(
            self.factory,
            "create table en_zh_dict(ID, text, content);\n"
            "create index en_zh_dict_text on en_zh_dict(text);\n"
            f"insert into en_zh_dict values\n{rows};\n",
        )

    def lookups(self, rows: list[tuple[str, str, str]]) -> None:
        """A lookup history as the factory app writes it: display, time, description."""
        self.stock.unlink(missing_ok=True)
        values = ",\n".join(
            f"(null, 'tempUser', {literal(display)}, '', {literal(what)}, {literal(at)},"
            f" {literal(at)}, -100, -100, -100, '', '', '')"
            for display, at, what in rows
        )
        sql(self.stock, f"{CREATE_HISTORY};\ninsert into history_table values\n{values};\n")

    def at_home(self, hub: str | None = None) -> None:
        (self.vw / "config.json").write_text(
            json.dumps({"api_url": hub or self.hub, "api_token": TOKEN}), encoding="utf-8"
        )

    # the helper

    def run(self, verb: str, body: object = None, env: dict | None = None) -> dict:
        """One call of the helper, as the hook makes it: the body in its .in file,
        its one line of JSON back."""
        self.work.mkdir(exist_ok=True)
        inbox = self.work / f"{verb}.in"
        if body is None:
            inbox.unlink(missing_ok=True)
        else:
            text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
            inbox.write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["sh", str(HELPER), verb],
            env=self.env | (env or {}),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert proc.stderr == "", f"{verb} said on stderr: {proc.stderr}"
        assert proc.stdout.count("\n") == 1 and proc.stdout.endswith("\n"), proc.stdout
        return json.loads(proc.stdout)

    def sync(self, env: dict | None = None) -> None:
        """The worker in the foreground: what dict-sync starts detached."""
        proc = subprocess.run(
            ["sh", str(HELPER), "sync"],
            env=self.env | (env or {}),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert proc.stdout == "" and proc.stderr == "", (proc.stdout, proc.stderr)

    def state(self) -> dict:
        return self.run("dict-state")

    def sources(self, **env: str) -> dict:
        return self.run("dict-sources", env=env)

    def open(self, source="words", scope="today", mode="en", gap=10, **env) -> dict:
        reply = self.run(
            "dict-open",
            {"source": source, "scope": scope, "mode": mode, "gap": gap},
            env=env,
        )
        self.sid = reply["sid"] if reply.get("ok") else ""
        return reply

    def call(self, verb: str, sid: str | None = None, **fields) -> dict:
        body = {"sid": self.sid if sid is None else sid, **fields}
        return self.run(f"dict-{verb}", body)

    def next(self, pos: int) -> dict:
        return self.call("next", pos=pos)

    def say(self, pos: int) -> dict:
        return self.call("say", pos=pos)

    def hint(self, pos: int) -> dict:
        return self.call("hint", pos=pos)

    def back(self, pos: int) -> dict:
        return self.call("back", pos=pos)

    def mark(self, pos: int, ok: bool) -> dict:
        return self.call("mark", pos=pos, ok=ok)

    def to_marking(self) -> dict:
        """Every slot to its end, as the page's timer does."""
        reply = self.state()["frame"]
        for _ in range(ROUND_MAX):
            if reply["phase"] != "reading":
                return reply
            reply = self.next(reply["pos"])
        raise AssertionError(f"the round never left its reading: {reply}")

    def mark_all(self, marks: list[bool]) -> dict:
        reply = self.to_marking()
        for pos, ok in enumerate(marks):
            reply = self.mark(pos, ok)
        return reply

    # what was left

    def current(self) -> str:
        path = self.dict / "CURRENT"
        return path.read_text().strip() if path.is_file() else ""

    def gen(self, name: str) -> Path:
        return self.dict / "gen" / self.current() / name

    def tsv(self, name: str) -> list[tuple[str, ...]]:
        path = self.gen(name)
        rows = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
        return [tuple(row.split("\t")) for row in rows]

    def session(self) -> dict:
        return json.loads((self.dict / "session.json").read_text(encoding="utf-8"))

    def words(self) -> list[dict]:
        return self.session()["words"]

    def heads(self) -> list[str]:
        return [word["head"] for word in self.words()]

    def results(self) -> list[dict]:
        """The whole marks in results.jsonl: a line that is no mark (a torn one,
        a blank one) is not one."""
        path = self.dict / "results.jsonl"
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        marks = []
        for line in text.splitlines():
            try:
                mark = json.loads(line)
            except ValueError:
                continue
            if isinstance(mark, dict) and "id" in mark:
                marks.append(mark)
        return marks

    def log(self, name: str) -> list[str]:
        path = self.knobs / name
        return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []

    def wait_until(self, holds, timeout: float = 10.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if holds():
                return True
            time.sleep(0.02)
        return holds()

    def readings(self, n: int) -> bool:
        return len([line for line in self.log("tts.log") if line.startswith("tts --")]) >= n

    def release(self, n: int) -> None:
        (self.knobs / f"release.{n}").touch()

    def settle(self) -> None:
        """Whatever a test left reading is let end, and the helper's worker is gone."""
        for n in range(1, 12):
            self.release(n)
        self.wait_until(
            lambda: (
                len([line for line in self.log("tts.log") if line == "tts end"])
                >= len([line for line in self.log("tts.log") if line.startswith("tts --")])
            ),
            timeout=3.0,
        )


@pytest.fixture
def pen(tmp_path, stubs, flock_cmd, hub) -> Pen:
    pen = Pen(tmp_path, stubs, flock_cmd, hub)
    pen.dictionary()
    yield pen
    pen.settle()


@pytest.fixture
def ready(pen) -> Pen:
    """A pen at home after one sync: its own lookups and the hub's list are on it."""
    pen.lookups(LOOKUPS)
    Hub.words = WORDS
    pen.at_home()
    pen.sync()
    assert (pen.state()["sync"], pen.state()["step"]) == ("done", 5)
    return pen


def asked_paths() -> list[str]:
    return [path for _, path, _, _, _ in Hub.asked]


def posts() -> list[list[dict]]:
    return [ask[4]["marks"] for ask in Hub.asked if ask[1] == "/api/pen/dictation/results"]


def cursor(pen: Pen) -> str:
    path = pen.dict / "results.cursor"
    return path.read_text().strip() if path.is_file() else "0"


def test_the_helper_is_posix_sh_for_the_pens_busybox_ash():
    subprocess.run(["sh", "-n", str(HELPER)], check=True)
    dash = shutil.which("dash")
    if dash:
        subprocess.run([dash, "-n", str(HELPER)], check=True)
    assert HELPER.stat().st_mode & 0o111, "housekeeping.sh starts it from flash by its name"


def test_housekeeping_starts_the_sync_once_a_minute():
    """docs/research/dictation.md, section 9: the sync runs once a minute from
    housekeeping.sh, so that a round made away from home is in the backend within
    a minute of coming home (RD6). dict-sync answers at once and leaves the work
    to a worker, as the lookup sync does."""
    script = UNIFIED.parent / "pen-scripts" / "housekeeping.sh"
    subprocess.run(["sh", "-n", str(script)], check=True)
    text = script.read_text(encoding="utf-8")
    assert (
        '[ -x "$VW_DIR/unified/dict_once.sh" ] && "$VW_DIR/unified/dict_once.sh" dict-sync '
        ">/dev/null 2>&1 &\n"
    ) in text
    assert "[ $((now - last)) -ge 60 ] || exit 0" in text, "at most once a minute"
    assert "dict_once.sh" in HELPER.read_text(encoding="utf-8")
    assert "( trap '' HUP; exec \"$0\" sync ) >/dev/null 2>&1 </dev/null &" in HELPER.read_text(
        encoding="utf-8"
    ), "dict-sync returns at once"


def test_the_dispatcher_hands_dict_to_the_helper(tmp_path, pen):
    dispatcher = DISPATCHER.read_text(encoding="utf-8")
    subprocess.run(["sh", "-n", str(DISPATCHER)], check=True)
    assert '    dict-*) exec "$UNIFIED/dict_once.sh" "$verb" ;;\n' in dispatcher
    # And for real: the dispatcher beside the helper, with its work directory ours.
    shipped = tmp_path / "unified"
    shipped.mkdir()
    shutil.copy(HELPER, shipped / "dict_once.sh")
    (shipped / "pen_cmd.sh").write_text(
        dispatcher.replace("WORK=/tmp/vibewand-pen-cmd", f"WORK={pen.work}"), encoding="utf-8"
    )
    for verb, ok in [("dict-state", True), ("dict-nothing", False)]:
        proc = subprocess.run(
            ["sh", str(shipped / "pen_cmd.sh"), verb],
            env=pen.env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert proc.stderr == "" and proc.stdout.count("\n") == 1, proc
        assert json.loads(proc.stdout)["ok"] is ok


def test_before_the_first_sync_the_first_page_is_empty_and_no_round_opens(pen):
    assert pen.current() == ""
    assert pen.state() == {
        "ok": True,
        "sync": "never",
        "at": "",
        "last": "",
        "step": 0,
        "sent": 0,
        "words": 0,
        "books": 0,
        "bad": 0,
        "running": False,
        "frame": None,
    }
    assert pen.sources() == {
        "ok": True,
        "mode": "en",
        "gap": 10,
        "sync": "never",
        "running": False,
        "words": {"today": 0, "3d": 0, "7d": 0, "r50": 0, "r100": 0, "all": 0},
        "wrong": 0,
        "books": [],
        "frame": None,
    }
    assert pen.open() == {"ok": False, "error": "no_words", "frame": None}
    assert not (pen.dict / "session.json").exists()


def test_with_no_credentials_the_sync_runs_step_one_alone_and_says_away(pen):
    pen.lookups(LOOKUPS)
    pen.sync()

    state = pen.state()
    assert (state["sync"], state["step"], state["sent"], state["words"], state["books"]) == (
        "away",
        1,
        0,
        0,
        0,
    )
    assert state["at"] and state["last"] == "", "no sync was ever done"
    assert Hub.asked == [], "nothing was asked of the hub"
    # The pen's own data is published all the same, so 当天 is right away from home.
    assert pen.current() == "1"
    assert pen.tsv("local.tsv") == LOCAL
    # What the dictionary said of each, asked by its folded text. A fragment, and a
    # Chinese text, come back with no headword: they are never dictated.
    # spelled, the fifth, is the spelling each was answered for.
    assert {row[0]: row for row in pen.tsv("dict.tsv")} == {
        "apple": ("apple", "apple", "", "苹果", "apple"),  # no short meaning: the first sense
        "ghe": ("ghe", "", "", "", "GHe"),
        "j4": ("j4", "", "", "", "J4"),
        "monday": ("monday", "Monday", "星期一", "星期一", "monday"),  # a scan that left monday
        "polish": ("polish", "polish", "磨光", "磨光", "polish"),  # polish beside Polish
        "苹果": ("苹果", "", "", "", "苹果"),
    }
    assert pen.tsv("words.tsv") == [] and pen.tsv("books.tsv") == []
    assert (pen.dict / "sync-state.json").read_bytes() == (pen.work / "dictation.json").read_bytes()
    assert len((pen.work / "dictation.json").read_bytes()) < 8192, "the hook serves 8 KB at most"
    assert pen.sources()["words"] == {"today": 2, "3d": 2, "7d": 3, "r50": 3, "r100": 3, "all": 3}


def test_a_hub_that_does_not_answer_is_away_too(pen):
    pen.lookups(LOOKUPS)
    pen.at_home("http://127.0.0.1:9/")
    pen.sync()
    assert (pen.state()["sync"], pen.state()["step"], pen.current()) == ("away", 1, "1")
    assert Hub.asked == []
    assert pen.open(scope="7d")["count"] == 3


def test_the_headword_among_heads_that_fold_alike_is_the_word_s_own_spelling(pen):
    # Measured on the pen (2026-12-16, 22:35): 1,274 of the folded headwords are
    # ambiguous (ABA / aba, Abo / abo). A scan that left monday is shown as Monday;
    # polish stays polish beside Polish.
    pen.lookups(
        [
            ("monday", "2026-12-15 23:59:30", description("monday")),
            ("polish", "2026-12-15 23:00:00", description("polish")),
        ]
    )
    pen.sync()
    assert {row[0]: row[1] for row in pen.tsv("dict.tsv")} == {
        "monday": "Monday",
        "polish": "polish",
    }
    pen.open(scope="today")
    monday = next(word for word in pen.words() if word["text"] == "monday")
    assert monday == {
        "text": "monday",
        "head": "Monday",
        "zh": "星期一",
        "hinted": False,
        "ok": None,
        "read": False,
    }


def test_the_headword_is_the_capital_when_that_is_how_it_came_and_lower_case_before_the_first(pen):
    pen.lookups(
        [
            ("Polish", "2026-12-15 23:00:00", description("Polish")),
            (
                "Aba",
                "2026-12-15 22:00:00",
                description("Aba"),
            ),  # neither ABA nor aba: the lower-case head
        ]
    )
    pen.sync()
    assert {row[0]: row[1] for row in pen.tsv("dict.tsv")} == {"polish": "Polish", "aba": "aba"}


def test_the_dictionary_is_asked_only_for_what_is_new(pen):
    pen.lookups(LOOKUPS)
    pen.sync()
    answered = pen.tsv("dict.tsv")
    # With nothing new the dictionary is not even opened: a sync goes on without it.
    pen.factory.unlink()
    pen.sync()
    assert (pen.state()["sync"], pen.state()["step"], pen.current()) == ("away", 1, "2")
    assert pen.tsv("dict.tsv") == answered
    # A new lookup needs it, and without it the sync stops before CURRENT moves.
    pen.lookups(LOOKUPS + [("cat", "2026-12-15 23:59:59", description("cat"))])
    pen.sync()
    assert (pen.state()["sync"], pen.state()["step"], pen.current()) == ("away", 1, "2")
    assert pen.tsv("dict.tsv") == answered


@pytest.mark.parametrize(
    ("minute", "counts"),
    [
        (BEFORE_MIDNIGHT, {"today": 3, "3d": 5, "7d": 8, "r50": 9, "r100": 9, "all": 9}),
        (AFTER_MIDNIGHT, {"today": 1, "3d": 5, "7d": 8, "r50": 9, "r100": 9, "all": 9}),
    ],
)
def test_the_counts_and_the_rounds_follow_the_pen_s_calendar_day(ready, pen, minute, counts):
    assert pen.sources(NOW=minute)["words"] == counts

    today = pen.open(scope="today", NOW=minute)
    expected_today = ["Monday", "apple", "elephant"] if minute == BEFORE_MIDNIGHT else ["dog"]
    assert pen.heads() == expected_today
    assert (today["count"], today["of"]) == (len(expected_today), len(expected_today))
    pen.call("close")

    pen.open(scope="3d", NOW=minute)
    # Newest first; a word the pen looked up at 23:59:30 is Monday, once.
    expected_3d = (
        ["Monday", "apple", "elephant", "cat", "tiger"]
        if minute == BEFORE_MIDNIGHT
        else ["dog", "Monday", "apple", "elephant", "cat"]
    )
    assert pen.heads() == expected_3d, (
        "tiger was looked up on the 13th: in before midnight, out after"
    )
    pen.call("close")

    pen.open(scope="7d", NOW=minute)
    expected_7d = (
        ["Monday", "apple", "elephant", "cat", "tiger", "polish", "zebra", "lion"]
        if minute == BEFORE_MIDNIGHT
        else ["dog", "Monday", "apple", "elephant", "cat", "tiger", "polish", "zebra"]
    )
    assert pen.heads() == expected_7d, (
        "lion was looked up on the 9th: in before midnight, out after"
    )


def test_a_random_scope_draws_from_every_known_word(ready, pen):
    for scope, n in [("r50", 9), ("r100", 9)]:
        pen.open(scope=scope)
        assert sorted(pen.heads()) == sorted(
            ["Monday", "apple", "elephant", "dog", "cat", "tiger", "polish", "zebra", "lion"]
        )
        assert pen.session()["of"] == n
        pen.call("close")


def test_a_word_in_both_lists_is_one_word_and_takes_the_later_time(ready, pen):
    rows = {row[0]: row for row in pen.tsv("words.tsv")}
    # The hub's time with its offset is the day before in sqlite's date(); cut to
    # its first 19 characters, with the T a space, it is the pen's own way.
    assert rows["monday"][:4] == ("monday", "2026-12-15 18:51:05", "1", "")
    assert rows["apple"][1] == "2026-12-15 09:00:00"
    assert [row for row in pen.tsv("local.tsv") if row[0] == "apple"] == [
        ("apple", "2026-12-15 18:51:05", "1", "n. 苹果")
    ]
    pen.open(scope="today")
    apples = [word for word in pen.words() if word["head"] == "apple"]
    assert len(apples) == 1 and apples[0]["zh"] == "苹果", "the later time, and its detail"
    assert pen.sources()["words"]["all"] == 9, "monday and apple are one word each"


def test_a_fragment_is_passed_over_in_silence(ready, pen):
    answered = {row[0]: row[1] for row in pen.tsv("dict.tsv")}
    assert (answered["ghe"], answered["j4"], answered["tbarley"]) == ("", "", "")
    pen.open(scope="7d")
    assert not {"GHe", "J4", "Tbarley"} & set(pen.heads())
    pen.call("leave")
    # A day with nothing but a scope of fragments: the scope is empty and takes no tap.
    later = "2026-12-17 00:05:00"
    assert pen.sources(NOW=later)["words"]["today"] == 0
    refused = pen.open(scope="today", NOW=later)
    assert (refused["ok"], refused["error"]) == (False, "no_words")
    assert refused["frame"]["sid"] == pen.sources()["frame"]["sid"], "the round that waits"


def test_every_verb_of_the_round_answers_the_frame(ready, pen):
    pen.open(scope="3d")
    sid = pen.sid

    opened = pen.call("resume")
    assert opened["paused"] is True, "a session in its reading comes back paused"
    assert pen.call("continue")["paused"] is False
    assert pen.say(0) == opened | {"paused": False}, "an English round is the page's own"
    assert pen.hint(2)["stale"] is True
    hinted = pen.hint(0)
    assert (hinted["hinted"], hinted["hint"], hinted["hinted_n"]) == (True, "星期一", 1)
    assert pen.next(0)["pos"] == 1
    assert [word["read"] for word in pen.words()[:2]] == [True, False]
    assert pen.next(1)["pos"] == 2
    ended = pen.call("end")
    assert (ended["phase"], ended["pos"], ended["count"], ended["of"]) == ("marking", 0, 3, 3)
    assert pen.back(0)["stale"] is True, "there is no word before the first"
    assert pen.mark(0, ok=False)["pos"] == 1
    assert pen.back(1)["pos"] == 0
    taken_back = pen.mark(0, ok=True)
    assert (taken_back["right"], taken_back["wrong"]) == (1, 0)
    assert pen.mark(1, ok=False)["pos"] == 2
    last = pen.mark(2, ok=True)
    assert (last["phase"], last["pos"], last["count"], last["of"]) == ("done", 3, 3, 3)
    assert (last["right"], last["wrong"], last["hinted_n"]) == (2, 1, 1)
    assert (last["text"], last["zh"], last["hint"]) == ("", "", ""), "no word is in place"
    again = pen.call("again")
    assert (again["phase"], again["paused"], again["round"], again["pos"], again["count"]) == (
        "reading",
        False,
        2,
        0,
        1,
    )
    assert pen.heads() == ["apple"]
    assert pen.sources()["frame"]["sid"] == sid, "the first page carries the round in place"

    for reply in [opened, hinted, ended, last, again]:
        assert list(reply) == FRAME, "the frame's keys, in the helper's order"
        assert reply["sid"] == sid and reply["stale"] is False

    # The encore is left while it reads: it waits, and only a round that is over
    # can be closed; so this one is ended, left and gone, and nothing more leaves.
    published = len(pen.results())
    assert pen.call("leave")["paused"] is True
    assert pen.call("close")["stale"] is True, "a reading is never closed"
    assert (pen.dict / "session.json").exists()
    pen.call("end")
    assert pen.call("leave")["phase"] == "done"
    assert pen.call("close")["ok"] is True
    assert not (pen.dict / "session.json").exists()
    assert len(pen.results()) == published
    assert pen.sources()["frame"] is None


def test_a_body_that_is_missing_or_wrong_answers_no_body_and_nothing_moves(ready, pen):
    pen.open(scope="3d")
    before = (pen.dict / "session.json").read_bytes()
    # An error carries the frame of the round in place: a page is never left
    # without what it may show.
    refused = {"ok": False, "error": "no_body", "frame": pen.state()["frame"]}
    assert refused["frame"]["phase"] == "reading"
    for verb in [
        "dict-open",
        "dict-next",
        "dict-say",
        "dict-hint",
        "dict-pause",
        "dict-end",
        "dict-mark",
        "dict-back",
        "dict-leave",
        "dict-close",
        "dict-prefs",
    ]:
        for bad in [None, "not json", "{}"]:
            assert pen.run(verb, bad) == refused, (verb, bad)
    assert pen.run("dict-prefs", {"mode": "fr", "gap": 10}) == refused
    assert (
        pen.run("dict-open", {"source": "words", "scope": "today", "mode": "en", "gap": 12})
        == refused
    )
    assert (pen.dict / "session.json").read_bytes() == before
    assert pen.results() == [] and pen.log("tts.log") == []
    assert pen.log("stops.log") == ["stop"], "the open silenced the pen, and nothing since"
    # ... or with a value the verb does not name, asked where the verb applies.
    pen.to_marking()
    marking = (pen.dict / "session.json").read_bytes()
    assert pen.run("dict-mark", {"sid": pen.sid, "pos": 0, "ok": "yes"}) == {
        "ok": False,
        "error": "no_body",
        "frame": pen.state()["frame"],
    }
    assert (pen.dict / "session.json").read_bytes() == marking
    assert pen.results() == [] and pen.log("tts.log") == []


def test_a_change_asked_of_another_word_or_moment_is_stale_and_nothing_moves(ready, pen):
    pen.open(scope="3d")
    before = (pen.dict / "session.json").read_bytes()

    assert pen.mark(0, ok=True)["stale"] is True, "a mark while the pen reads"
    assert pen.hint(3)["stale"] is True
    assert pen.next(2)["stale"] is True, "a word that is not in place"
    assert pen.run("dict-next", {"sid": "20261216T214005-431-a7f3", "pos": 0})["stale"] is True
    assert (pen.dict / "session.json").read_bytes() == before

    pen.call("end")
    assert pen.call("again")["stale"] is True, "only a round that is over is heard again"
    assert pen.results() == [], "nothing moved, and nothing left the pen"


def test_the_marks_are_published_once_when_the_last_word_is_marked(ready, pen):
    pen.open(scope="7d")
    pen.to_marking()
    for pos in range(7):
        pen.mark(pos, ok=pos % 2 == 0)
        assert pen.results() == [], "nothing leaves the pen while the page stays on the marking"
    last = pen.mark(7, ok=True)
    assert (last["phase"], last["right"], last["wrong"]) == ("done", 5, 3)

    lines = pen.results()
    assert [line["id"] for line in lines] == [f"{pen.sid}-1-{place}" for place in range(1, 9)]
    assert lines[0] == {
        "id": f"{pen.sid}-1-1",
        "at": lines[0]["at"],
        "source": "words",
        "scope": "7d",
        "mode": "en",
        "gap": 10,
        "round": 1,
        "of": 8,
        "hint": False,
        "text": "Monday",
        "ok": True,
    }
    assert re.fullmatch(MOMENT, lines[0]["at"])
    assert [line["ok"] for line in lines] == [True, False] * 3 + [True, True]
    assert all(line["of"] == 8 and line["round"] == 1 for line in lines)
    # Once is once: the score page leaving, a late verb, none of it publishes again.
    pen.call("leave")
    pen.call("close")
    assert len(pen.results()) == 8


def test_leaving_the_marking_publishes_what_was_marked_so_far_and_of_says_how_many(ready, pen):
    pen.open(scope="7d")
    pen.next(0)
    pen.next(1)
    ended = pen.call("end")
    assert (ended["phase"], ended["count"], ended["of"]) == ("marking", 3, 3), "of is what was read"

    pen.mark(0, ok=True)
    pen.mark(1, ok=False)
    left = pen.call("leave")
    assert (left["phase"], left["count"], left["pos"], left["right"], left["wrong"]) == (
        "done",
        2,
        2,
        1,
        1,
    )
    # The round held three words; two were marked before the child left.
    assert [(line["text"], line["ok"], line["of"]) for line in pen.results()] == [
        ("Monday", True, 3),
        ("apple", False, 3),
    ]
    pen.call("close")
    assert len(pen.results()) == 2


def test_the_wrong_words_are_counted_kept_in_order_and_heard_again(ready, pen):
    pen.open(scope="7d")
    pen.mark_all([True, False, False, True, False, True, True, True])
    assert pen.sources()["wrong"] == 3

    again = pen.call("again")
    assert (again["round"], again["count"], again["of"]) == (2, 3, 3)
    assert pen.heads() == ["apple", "elephant", "tiger"], "in the order they were marked wrong"
    pen.call("close")

    pen.open(source="wrong")
    assert pen.heads() == ["apple", "elephant", "tiger"]
    pen.mark_all([True, False, True])
    assert pen.sources()["wrong"] == 1, "the latest mark is what counts"
    assert [(line["source"], line["scope"]) for line in pen.results()[-3:]] == [("wrong", "")] * 3


def test_back_keeps_a_mark_changeable_until_it_is_published(ready, pen):
    pen.open(scope="3d")
    pen.to_marking()
    pen.mark(0, ok=True)
    pen.mark(1, ok=True)
    pen.back(2)
    pen.mark(1, ok=False)
    pen.mark(2, ok=True)
    pen.mark(3, ok=True)
    pen.mark(4, ok=False)
    assert [(line["text"], line["ok"]) for line in pen.results()] == [
        ("Monday", True),
        ("apple", False),
        ("elephant", True),
        ("cat", True),
        ("tiger", False),
    ]


def test_two_rounds_started_in_one_second_never_share_an_id(pen):
    pen.lookups(LOOKUPS)
    pen.sync()
    (pen.knobs / "stamp").write_text("20261216T214005")
    first = pen.open(scope="7d")
    second = pen.open(scope="7d")
    assert first["sid"] != second["sid"]
    for reply in [first, second]:
        assert re.fullmatch(SID, reply["sid"]), reply["sid"]
        assert reply["sid"].startswith("20261216T214005-")


def test_a_hint_is_the_letters_count_in_a_chinese_round_and_the_meaning_in_an_english_one(
    ready, pen
):
    pen.open(scope="7d", mode="zh")
    assert pen.hint(0)["hint"] == "M _ _ _ _ _（6 个字母）"
    pen.call("close")
    pen.open(scope="7d", mode="en")
    assert pen.hint(0)["hint"] == "星期一"
    # A word given a hint is marked as such in what leaves the pen.
    pen.to_marking()
    pen.mark(0, ok=True)
    pen.call("leave")
    assert [line["hint"] for line in pen.results()] == [True]


def test_the_chinese_is_the_first_sense_cut_and_without_its_part_of_speech(pen):
    pen.lookups(
        [
            ("quickly", "2026-12-15 10:00:00", description("quickly", "adv. 很快地，迅速地；立即")),
            ("put", "2026-12-15 11:00:00", description("put")),
            ("T-shirt", "2026-12-15 12:00:00", description("T-shirt")),
            ("ice cream", "2026-12-15 13:00:00", description("ice cream")),
            ("archaeology", "2026-12-15 14:00:00", description("archaeology")),
            ("sympathetic", "2026-12-15 15:00:00", description("sympathetic")),
        ]
    )
    Hub.words = [
        word("elephant", "2026-12-15T10:00:00+08:00", 1, "n. 大象；象"),
        word("tiger", "2026-12-15T09:00:00+08:00"),
    ]
    pen.at_home()
    pen.sync()
    pen.open(scope="7d")
    assert {word["head"]: word["zh"] for word in pen.words()} == {
        "quickly": "很快地",  # the detail's first sense: at its first ，, its adv. off
        "put": "放",  # v.&n. is a part of speech too
        "T-shirt": "T恤",  # a capital is no part of speech
        "ice cream": "冰淇淋",  # no short meaning: the first sense
        "archaeology": "考古学是研究古代人类历史",  # at 12 characters
        "sympathetic": "有同情心的",  # at the first ，
        "elephant": "大象",  # the hub's detail: at its first ；, its n. off
        "tiger": "老虎",  # the dictionary's first sense
    }


def test_a_book_is_dictated_whole_in_its_order_with_the_parent_s_meaning_first(pen):
    long_word = "q" * 150
    Hub.books = [
        book(
            BOOK,
            "四年级上\tUnit 1",
            "2026-12-16T21:40:05+08:00",
            [
                ("Zebra", "斑马"),
                ("xylophone", ""),
                ("living room", ""),
                ("notaword", "家长给\n的意思"),
                (long_word, "很" * 150),
            ],
        )
    ]
    pen.lookups(LOOKUPS)
    pen.at_home()
    pen.sync()
    # A tab or a line break in a field is a space in the file.
    assert pen.tsv("books.tsv") == [(BOOK, "四年级上 Unit 1", "2026-12-16T21:40:05+08:00", "5")]
    assert (pen.gen("books") / f"{BOOK}.tsv").read_text(encoding="utf-8").splitlines()[:4] == [
        "Zebra\t斑马",
        "xylophone\t",
        "living room\t",
        "notaword\t家长给 的意思",
    ]
    assert pen.sources()["books"] == [
        {
            "id": BOOK,
            "name": "四年级上 Unit 1",
            "updated": "2026-12-16T21:40:05+08:00",
            "count": 5,
            "wrong": 0,
        }
    ]

    opened = pen.open(source=f"book:{BOOK}")
    words = pen.words()
    # A word of a book is dictated as the parent confirmed it, dictionary or not.
    assert [word["text"] for word in words] == [
        "Zebra",
        "xylophone",
        "living room",
        "notaword",
        long_word,
    ]
    assert [word["zh"] for word in words] == ["斑马", "木琴", "客厅", "家长给 的意思", "很" * 150]
    assert (pen.session()["scope"], opened["count"], opened["of"]) == ("", 5, 5)
    # A long word and a long meaning are cut to 120 characters, and the frame is
    # under a kilobyte all the same.
    for pos in range(4):
        pen.next(pos)
    frame = pen.state()["frame"]
    assert (frame["text"], frame["zh"]) == ("q" * 120, "很" * 120)
    assert len(json.dumps(frame, ensure_ascii=False).encode()) < 1024
    pen.to_marking()
    pen.mark(0, ok=False)
    pen.call("leave")
    assert {line["source"] for line in pen.results()} == {f"book:{BOOK}"}
    assert pen.sources()["books"][0]["wrong"] == 1


def test_at_home_the_sync_takes_the_marks_the_books_and_the_words_in_order(pen):
    pen.lookups(LOOKUPS)
    pen.sync()
    pen.open(scope="today")
    pen.mark_all([True, False])
    Hub.words = WORDS
    other = book(OTHER, "第二本", "2026-12-16T21:50:00+08:00", [("cat", "")])
    Hub.books = [book(BOOK, "第一本", "2026-12-16T21:40:05+08:00", [("Zebra", "斑马")]), other]
    pen.at_home()
    Hub.asked.clear()

    pen.sync()
    state = pen.state()
    assert (state["sync"], state["step"], state["sent"], state["words"], state["books"]) == (
        "done",
        5,
        2,
        10,
        2,
    )
    assert state["at"] == state["last"] and state["bad"] == 0
    assert asked_paths() == [
        "/healthz",
        "/api/pen/dictation/results",
        "/api/pen/wordbooks",
        f"/api/pen/wordbooks/{BOOK}",
        f"/api/pen/wordbooks/{OTHER}",
        "/api/words",
    ]
    assert Hub.asked[-1][2] == {"limit": ["100000"]}, "the whole list in one request"
    assert {ask[3] for ask in Hub.asked if ask[1] != "/healthz"} == {"Bearer " + TOKEN}
    assert Hub.asked[0][3] is None, "the probe of the hub carries no token"
    assert [line["id"] for line in posts()[0]] == [f"{pen.sid}-1-1", f"{pen.sid}-1-2"]
    assert cursor(pen) == "2"
    assert len(pen.tsv("words.tsv")) == 10
    assert {row[0] for row in pen.tsv("books.tsv")} == {BOOK, OTHER}
    assert pen.current() == "2"

    # A book whose updated did not move is carried, not asked for.
    other["updated"] = "2026-12-16T22:00:00+08:00"
    other["entries"], other["count"] = [{"text": "dog", "hint": "狗"}], 1
    Hub.asked.clear()
    pen.sync()
    assert asked_paths() == [
        "/healthz",
        "/api/pen/wordbooks",
        f"/api/pen/wordbooks/{OTHER}",
        "/api/words",
    ]
    assert pen.current() == "3"
    assert not (pen.dict / "gen" / "4").exists()
    assert {path.name for path in (pen.dict / "gen").iterdir()} == {
        "2",
        "3",
    }, "the generation before is kept for a reader that took CURRENT a moment ago"
    before = pen.dict / "gen" / "2"
    assert (before / "books" / f"{OTHER}.tsv").read_text() == "cat\t\n", "and is as it was"
    assert (pen.gen("books") / f"{OTHER}.tsv").read_text() == "dog\t狗\n"
    # What is carried is the old generation's own file, not a copy the flash saw again.
    assert os.path.samefile(before / "books" / f"{BOOK}.tsv", pen.gen("books") / f"{BOOK}.tsv")
    assert not os.path.samefile(
        before / "books" / f"{OTHER}.tsv", pen.gen("books") / f"{OTHER}.tsv"
    )


def test_generations_do_not_pile_up_while_the_pen_is_away(pen):
    pen.lookups(LOOKUPS)
    for _ in range(3):
        pen.sync()
    assert pen.current() == "3"
    assert {path.name for path in (pen.dict / "gen").iterdir()} == {"2", "3"}
    first = pen.dict / "gen" / "2"
    assert os.path.samefile(first / "words.tsv", pen.gen("words.tsv"))
    assert not os.path.samefile(first / "dict.tsv", pen.gen("dict.tsv")), (
        "the dictionary's answers are appended to the copy"
    )


def test_taken_already_there_and_rejected_move_the_cursor_and_the_rest_wait(pen):
    pen.lookups(LOOKUPS)
    pen.sync()
    pen.open(scope="today")
    pen.mark_all([True, False])
    sid = "20261216T214005-431-a7f3"
    # Three lines the way the helper keeps them: one the hub already has, one it
    # refuses, one it says nothing of; and two more behind them.
    Hub.have.add(f"{sid}-1-5")
    Hub.pass_over.add(f"{sid}-1-7")
    with (pen.dict / "results.jsonl").open("a", encoding="utf-8") as file:
        file.write(mark_line(sid, 4, "cat"))
        file.write(mark_line(sid, 5, "dog"))
        file.write(mark_line(sid, 6, "x" * 41))
        file.write(mark_line(sid, 7, "lion"))
        file.write(mark_line(sid, 8, "cat"))
        file.write(mark_line(sid, 9, "dog"))
    pen.at_home()
    pen.sync()

    # One batch holds every line after the cursor: eight here.
    assert [line["id"] for line in posts()[0]] == [f"{pen.sid}-1-{n}" for n in (1, 2)] + [
        f"{sid}-1-{n}" for n in range(4, 10)
    ]
    # Five pass: the round's two, cat, dog (had already) and the refused one. The
    # line the hub said nothing of is the sixth, and the two behind it wait.
    assert cursor(pen) == "5"
    bad = (pen.dict / "results-bad.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["id"] for line in bad] == [f"{sid}-1-6"]
    assert json.loads(bad[0])["error"] == 'has a "text" longer than 40 characters'
    state = pen.state()
    assert (state["sync"], state["step"], state["sent"], state["bad"]) == ("done", 5, 4, 1)

    # Next time the ones behind it go, and it with them: a refused line is never
    # sent twice.
    Hub.pass_over.clear()
    pen.sync()
    assert [line["id"] for line in posts()[1]] == [f"{sid}-1-{n}" for n in (7, 8, 9)]
    assert cursor(pen) == "8"
    assert len((pen.dict / "results-bad.jsonl").read_text(encoding="utf-8").splitlines()) == 1
    pen.sync()
    assert len(posts()) == 2, "nothing is left to send"


def test_the_marks_go_in_batches_of_fifty(pen):
    pen.lookups(LOOKUPS)
    pen.sync()
    pen.at_home()
    sid = "20261216T214005-431-a7f3"
    (pen.dict / "results.jsonl").write_text(
        "".join(mark_line(sid, n, "cat") for n in range(1, 121)), encoding="utf-8"
    )
    pen.sync()
    assert [len(post) for post in posts()] == [50, 50, 20]
    assert (posts()[0][0]["id"], posts()[-1][-1]["id"]) == (f"{sid}-1-1", f"{sid}-1-120")
    assert cursor(pen) == "120"
    assert pen.state()["sent"] == 120


def test_a_sync_that_stops_at_a_step_leaves_current_where_it_was(ready, pen):
    Hub.books = [book(BOOK, "第一本", "2026-12-16T21:40:05+08:00", [("Zebra", "斑马")])]
    pen.sync()
    good = pen.state()
    assert (good["sync"], good["step"], pen.current()) == ("done", 5, "2")
    names = ["words.tsv", "books.tsv", "dict.tsv", "local.tsv"]
    before = {name: pen.gen(name).read_bytes() for name in names}
    for route, step in [
        ("/api/pen/dictation/results", 1),
        ("/api/pen/wordbooks", 2),
        ("/api/words", 3),
    ]:
        pen.open(scope="today")
        pen.mark_all([True, False, True])
        Hub.fail = {route: 500}
        pen.sync()
        state = pen.state()
        assert (state["sync"], state["step"]) == ("away", step), route
        assert state["last"] == good["at"], "with the time of the last sync that was done"
        assert pen.current() == "2", "CURRENT is where it was"
        assert not (pen.dict / "gen" / "3").exists(), "the half-built generation is gone"
        assert {name: pen.gen(name).read_bytes() for name in names} == before
        assert state["running"] is False
        assert (state["words"], state["books"]) == (10, 1), "counted from the generation in use"
    # A book that moved, and the hub failing on it.
    Hub.books[0]["updated"] = "2026-12-16T22:00:00+08:00"
    Hub.fail = {f"/api/pen/wordbooks/{BOOK}": 500}
    pen.sync()
    assert (pen.state()["sync"], pen.state()["step"], pen.current()) == ("away", 2, "2")
    assert [row[2] for row in pen.tsv("books.tsv")] == ["2026-12-16T21:40:05+08:00"]
    # The phone put down, and a reply that is not JSON, stop it the same way.
    for route, step in [("/api/pen/wordbooks", 2), ("/api/words", 3)]:
        Hub.fail = {route: 0}
        pen.sync()
        assert (pen.state()["sync"], pen.state()["step"], pen.current()) == ("away", step, "2")
    Hub.fail = {}
    pen.open(scope="today")
    pen.mark_all([True, False, True])
    Hub.raw.add("/api/pen/dictation/results")
    pen.sync()
    assert (pen.state()["sync"], pen.state()["step"], pen.current()) == ("away", 1, "2")
    Hub.raw.clear()

    # What was taken is kept, and with the hub whole again the sync goes on.
    pen.sync()
    assert (pen.state()["sync"], pen.state()["step"], pen.current()) == ("done", 5, "3")
    assert [row[2] for row in pen.tsv("books.tsv")] == ["2026-12-16T22:00:00+08:00"]


def test_an_older_hub_s_404_on_the_new_routes_is_not_yet(pen):
    pen.lookups(LOOKUPS)
    pen.sync()
    pen.open(scope="today")
    pen.mark_all([True, False])
    Hub.words = WORDS
    pen.at_home()
    Hub.fail = {"/api/pen/dictation/results": 404, "/api/pen/wordbooks": 404}
    pen.sync()
    state = pen.state()
    assert (state["sync"], state["step"], state["sent"], state["words"]) == ("done", 5, 0, 10)
    assert pen.current() == "2"
    assert cursor(pen) == "0", "the marks wait for the release"
    assert pen.tsv("books.tsv") == []
    assert not (pen.dict / "results-bad.jsonl").exists()

    # The hub has word books now, and is asked again.
    Hub.fail = {}
    Hub.books = [book(BOOK, "第一本", "2026-12-16T21:40:05+08:00", [("Zebra", "斑马")])]
    pen.sync()
    assert [row[0] for row in pen.tsv("books.tsv")] == [BOOK]
    assert cursor(pen) == "2"
    # An older hub again: the generation keeps the books it had.
    Hub.fail = {"/api/pen/wordbooks": 404}
    pen.sync()
    assert [row[0] for row in pen.tsv("books.tsv")] == [BOOK]
    assert (pen.gen("books") / f"{BOOK}.tsv").is_file()


def test_dict_sync_answers_at_once_and_the_worker_does_the_rest(pen):
    pen.lookups(LOOKUPS)
    pen.at_home()
    Hub.slow["/healthz"] = 1.5
    stamp = pen.dict / "sync-state.json"
    before = stamp.stat().st_mtime_ns if stamp.is_file() else 0

    began = time.monotonic()
    reply = pen.run("dict-sync")
    answered = time.monotonic() - began

    assert reply == {"ok": True, "frame": None}
    assert answered < 1.2, "the verb answers at once; the sync is not its work"
    assert pen.wait_until(lambda: pen.state()["running"] is True), "the worker holds the lock"
    assert not stamp.is_file(), "and is still at the hub: nothing is written until the end"
    assert pen.wait_until(lambda: stamp.is_file() and stamp.stat().st_mtime_ns != before)
    assert (pen.state()["sync"], pen.state()["running"], pen.current()) == ("done", False, "1")


def test_dict_say_answers_at_once_and_the_chinese_is_read_twice(pen):
    pen.lookups(LOOKUPS)
    pen.sync()
    pen.open(scope="3d", mode="zh")

    began = time.monotonic()
    reply = pen.say(0)
    answered = time.monotonic() - began

    assert list(reply) == FRAME and reply["stale"] is False
    assert pen.wait_until(lambda: pen.readings(1))
    assert "tts end" not in pen.log("tts.log"), "the answer came while the sound was going"
    assert answered < 1.0
    pen.release(1)
    assert pen.wait_until(lambda: pen.readings(2)), "a second reading after the sound ended"
    pen.release(2)
    assert pen.wait_until(lambda: pen.log("tts.log").count("tts end") == 2)
    assert [line for line in pen.log("tts.log") if line.startswith("tts --")] == [
        "tts --tts-test 星期一",
        "tts --tts-test 星期一",
    ]
    assert pen.log("stops.log") == ["stop", "stop"], "at the open, and before the sound"


def test_a_sound_that_comes_after_its_slot_is_dropped_by_the_counter(pen):
    pen.lookups(LOOKUPS)
    pen.sync()
    pen.open(scope="3d", mode="zh")
    pen.say(0)
    assert pen.wait_until(lambda: pen.readings(1))
    # The next word's slot begins while the first reading is still going.
    pen.next(0)
    assert pen.log("stops.log") == ["stop", "stop", "stop"]
    assert pen.wait_until(lambda: "tts end" in pen.log("tts.log"))
    time.sleep(4 * float(pen.env["SAY_GAP"]))
    assert len([line for line in pen.log("tts.log") if line.startswith("tts --")]) == 1, (
        "the second reading never began"
    )
    # A newer 再读 is the same: its reading is the only one that follows.
    pen.say(1)
    assert pen.wait_until(lambda: pen.readings(2))
    pen.release(2)
    assert pen.wait_until(lambda: pen.log("tts.log").count("tts end") == 2)
    assert [line for line in pen.log("tts.log") if line.startswith("tts --")][
        1
    ] == "tts --tts-test 苹果"


def test_the_plan_s_voice_is_asked_as_speak_once_asks_under_short_timeouts(pen):
    pen.lookups(LOOKUPS)
    pen.sync()
    pen.open(scope="3d", mode="zh")
    pen.cloud.write_text('ARK_PLAN_API_KEY="a-key-for-the-test"\n', encoding="utf-8")

    pen.say(0)
    assert pen.wait_until(lambda: "aplay end 6" in pen.log("aplay.log")), (
        "two lines of sound, played"
    )
    asked = next(ask for ask in Hub.asked if ask[1] == "/api/v3/plan/tts/unidirectional")
    assert asked[4]["req_params"] == {
        "text": "星期一",
        "speaker": "zh_female_gaolengyujie_uranus_bigtts",
        "audio_params": {"format": "pcm", "sample_rate": 16000, "channel": 1, "bits": 16},
    }
    curl = next(line for line in pen.log("curl.log") if "plan/tts" in line)
    for flag in ["--connect-timeout 2", "--speed-limit 1", "--speed-time 3", "-m 12"]:
        assert flag in curl, flag
    assert pen.wait_until(
        lambda: len([line for line in pen.log("aplay.log") if line.startswith("aplay end")]) == 2
    ), pen.log("aplay.log")
    assert pen.log("tts.log") == [], "the plan answered: the pen's own voice is not used"


def test_when_the_plan_gives_no_sound_the_pen_s_own_voice_says_it(pen):
    pen.lookups(LOOKUPS)
    pen.sync()
    pen.open(scope="3d", mode="zh")
    pen.cloud.write_text('ARK_PLAN_API_KEY="a-key-for-the-test"\n', encoding="utf-8")
    Hub.fail["/api/v3/plan/tts/unidirectional"] = 500

    pen.say(0)
    assert pen.wait_until(lambda: pen.readings(1))
    assert pen.log("aplay.log") == [
        "aplay -q -D default -t raw -f S16_LE -r 16000 -c 1",
        "aplay end 0",
    ], "the plan was asked, and sent no sound"
    pen.release(1)
    assert pen.wait_until(lambda: pen.readings(2)), "the pair is read by whichever voice answers"


def test_the_choices_are_remembered_from_one_round_to_the_next(pen):
    assert (pen.sources()["mode"], pen.sources()["gap"]) == ("en", 10), "the defaults"
    assert pen.run("dict-prefs", {"mode": "zh", "gap": 15}) == {
        "ok": True,
        "mode": "zh",
        "gap": 15,
        "frame": None,
    }
    assert (pen.dict / "prefs.json").read_text() == '{"mode":"zh","gap":15}\n'
    assert (pen.sources()["mode"], pen.sources()["gap"]) == ("zh", 15)
    pen.lookups(LOOKUPS)
    pen.sync()
    pen.open(scope="3d", mode="en", gap=20)
    assert (pen.dict / "prefs.json").read_text() == '{"mode":"en","gap":20}\n'
    assert (pen.sources()["mode"], pen.sources()["gap"]) == ("en", 20)


def test_the_pen_s_own_lookups_are_its_last_thirty(pen):
    rows = [(f"2026-12-15 08:{minute:02d}:00", "cat") for minute in range(30)]
    rows += [(f"2026-12-15 09:{minute:02d}:00", "dog") for minute in range(4)]
    pen.lookups([(display, at, description(display)) for at, display in rows])
    pen.sync()
    # The stock app keeps 30 rows: the four oldest looks at cat are gone for good.
    assert sorted(row[:3] for row in pen.tsv("local.tsv")) == [
        ("cat", "2026-12-15 08:29:00", "26"),
        ("dog", "2026-12-15 09:03:00", "4"),
    ]


def test_an_unknown_verb_and_a_lost_disk_are_answered(pen, tmp_path):
    assert pen.run("dict-nothing") == {"ok": False, "error": "unknown_verb", "frame": None}
    (tmp_path / "file").write_text("a dictation directory that cannot be made")
    lost = pen.run("dict-sources", env={"DICT_DIR": f"{tmp_path}/file/dictation"})
    assert lost == {"ok": False, "error": "no_disk", "frame": None}


# ---- what the code review of 2026-12-17 found ----


def test_a_meaning_that_begins_with_a_quote_is_one_row_and_not_the_rest_of_the_book(pen):
    """SQLite's .import takes a leading quote as the start of a quoted field and
    reads on to the end of the file: a book of 201 rows came in as one row."""
    entries = [("elephant", '"猫')] + [(f"word{n}", "意思") for n in range(1, 200)]
    entries.append(("dog", "'狗"))
    Hub.books = [book(BOOK, "四年级上", "2026-12-16T21:40:05+08:00", entries)]
    pen.lookups(LOOKUPS)
    pen.at_home()
    pen.sync()

    rows = pen.tsv(f"books/{BOOK}.tsv")
    assert len(rows) == 201
    assert rows[:2] == [("elephant", "猫"), ("word1", "意思")], "the quote is what is lost"
    assert (rows[-1][0], rows[-1][1][:1]) == ("dog", "狗")
    assert pen.sources()["books"][0]["count"] == 201


def test_a_request_with_no_body_never_repeats_the_one_before(ready):
    ready.open(scope="today")
    assert ready.call("pause")["paused"] is True
    # The hook leaves a verb's .in file where it is when a request has no body.
    inbox = ready.work / "dict-continue.in"
    inbox.write_text(json.dumps({"sid": ready.sid}), encoding="utf-8")
    assert ready.call("continue")["paused"] is False
    assert not inbox.exists(), "the body was taken once"
    assert ready.call("pause")["paused"] is True
    # The same verb again with no body finds nothing, and does nothing.
    assert ready.run("dict-continue") == {
        "ok": False,
        "error": "no_body",
        "frame": ready.state()["frame"],
    }
    assert ready.state()["frame"]["paused"] is True, "a paused round stayed paused"


def test_a_torn_line_in_the_marks_neither_empties_the_first_page_nor_strands_the_marks(ready):
    ready.open(scope="today")
    ready.mark_all([True, False, True])
    whole = len(ready.results())
    torn = '{"id": "torn-1-1", "te'  # no line break: the pen died as it wrote it
    with (ready.dict / "results.jsonl").open("a", encoding="utf-8") as file:
        file.write(torn)
    sources = ready.sources()
    assert (sources["ok"], sources["wrong"]) == (True, 1), "the first page is whole"

    # A round marked after it is written on a line of its own.
    ready.open(scope="7d")
    second = ready.to_marking()["count"]
    ready.mark_all([True] * second)
    lines = ready.results()
    assert len(lines) == whole + second
    with (ready.dict / "results.jsonl").open(encoding="utf-8") as file:
        assert file.read().splitlines()[whole] == torn

    ready.at_home()
    ready.sync()
    sent = [line for batch in posts() for line in batch]
    assert sorted(line["id"] for line in sent) == sorted(line["id"] for line in lines)
    assert cursor(ready) == str(whole + 1 + second), "the torn line is passed over"
    assert [line["line"] for line in kept_back(ready)] == [torn]


def test_a_line_of_json_that_is_no_mark_is_kept_back_and_never_sent(ready):
    ready.open(scope="today")
    ready.mark_all([True, False, True])
    with (ready.dict / "results.jsonl").open("a", encoding="utf-8") as file:
        file.write("{}\n")

    ready.at_home()
    ready.sync()

    assert [line["id"] for batch in posts() for line in batch] == [
        line["id"] for line in ready.results()
    ]
    assert [(line["line"], line["error"]) for line in kept_back(ready)] == [("{}", "not a mark")]
    assert cursor(ready) == "4"


def test_a_mark_is_published_once_if_the_pen_dies_between_the_write_and_the_round(ready):
    ready.open(scope="today")
    reply = ready.to_marking()
    count = reply["count"]
    for pos in range(count - 1):
        ready.mark(pos, ok=True)
    # The last word was written by a helper that died before the round was done;
    # the page asks for the last mark again.
    with (ready.dict / "results.jsonl").open("a", encoding="utf-8") as file:
        file.write(mark_line(ready.sid, count, "first"))

    assert ready.mark(count - 1, ok=True)["phase"] == "done"

    after = (ready.dict / "results.jsonl").read_text(encoding="utf-8").splitlines()
    ids = [json.loads(line)["id"] for line in after]
    assert sorted(ids) == sorted(f"{ready.sid}-1-{n}" for n in range(1, count + 1))
    assert json.loads(after[0])["text"] == "first", "the hub will hear the first, once"


def test_a_book_deleted_on_the_hub_opens_no_longer(pen):
    Hub.books = [book(BOOK, "四年级上", "2026-12-16T21:40:05+08:00", [("elephant", "大象")])]
    pen.lookups(LOOKUPS)
    pen.at_home()
    pen.sync()
    assert pen.open(source=f"book:{BOOK}")["count"] == 1
    pen.call("leave")

    Hub.books = []
    pen.sync()

    assert pen.tsv("books.tsv") == []
    assert not (pen.gen("books") / f"{BOOK}.tsv").exists(), "its file went with the generation"
    refused = pen.open(source=f"book:{BOOK}")
    assert (refused["ok"], refused["error"]) == (False, "no_words")


def test_a_word_seen_under_a_new_spelling_is_answered_again(pen):
    pen.lookups(LOOKUPS)  # polish, 2026-12-12: beside Polish in the dictionary
    pen.sync()
    answered = {row[0]: row for row in pen.tsv("dict.tsv")}
    assert answered["polish"][1:] == ("polish", "磨光", "磨光", "polish")

    # The capital is scanned after it: the newest spelling is the word's own.
    pen.lookups(LOOKUPS + [("Polish", "2026-12-15 23:59:40", description("Polish"))])
    pen.sync()

    answered = {row[0]: row for row in pen.tsv("dict.tsv")}
    assert answered["polish"][1:] == ("Polish", "波兰的", "波兰的", "Polish")
    assert len(answered) == 6, "one fold is one line"
    pen.open(scope="7d")
    assert "Polish" in pen.heads(), "shown as the dictionary spells the word last scanned"


def test_a_paused_round_is_not_moved_on_by_a_late_tick_or_a_late_word(ready):
    ready.open(scope="today")
    assert ready.call("pause")["paused"] is True
    before = (ready.dict / "session.json").read_bytes()

    assert ready.next(0)["stale"] is True, "the tick of a timer that should have stopped"
    assert ready.say(0)["stale"] is True
    assert ready.hint(0)["stale"] is True
    assert (ready.dict / "session.json").read_bytes() == before
    assert ready.log("tts.log") == [], "nothing was read over the pause"

    assert ready.call("continue")["paused"] is False
    assert ready.next(0)["pos"] == 1


def test_only_a_round_that_is_over_is_closed_and_a_late_close_takes_no_encore(ready):
    ready.open(scope="today")
    assert ready.call("close")["stale"] is True, "a reading is left, never closed"
    assert (ready.dict / "session.json").exists()
    ready.mark_all([False, True, False, True])

    again = ready.call("again")
    assert again["round"] == 2
    # The score page's close, arriving after 错的再听一遍: the sid is the same.
    assert ready.call("close")["stale"] is True
    assert ready.call("resume")["round"] == 2, "the encore is there to be gone on with"


def test_the_worker_s_scratch_files_go_with_it_whatever_way_it_ends(ready):
    def scratch():
        return sorted(
            path.name
            for path in ready.work.iterdir()
            if path.name.startswith("dict-") and path.name != "dict-say.n"
        ) + sorted(path.name for path in ready.work.iterdir() if path.name.startswith("dict-db"))

    ready.sync()
    assert scratch() == [], "after a sync that is done"
    Hub.fail["/api/words"] = 500
    ready.sync()
    assert (ready.state()["sync"], ready.state()["step"]) == ("away", 3)
    assert scratch() == [], "and after one that stopped in the middle"


def kept_back(pen: Pen) -> list[dict]:
    path = pen.dict / "results-bad.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    return [json.loads(line) for line in lines]
