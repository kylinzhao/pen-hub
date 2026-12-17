"""语音速记 keeps its sound on the pen, the way 录音笔 does (the owner,
2026-12-16: “没网络的时候应该留在笔内部啊，就跟录音一样”).

`voice_once.sh voice-memo` used to send the WAV to the home hub and throw it
away, reached or not. Now the recording is first filed where the recorder's go,
under an id of its own (`memo-<time>`), so a phone on the pen's Wi-Fi and the
computer's bridge can play and download it with the recorder's page, and the hub
turns it into words when it can: at once at home, otherwise the next time the
memo page is opened.

The helper runs here under `sh` with every tool and path from the environment,
as `tests/test_recorder.py` runs the recorder's.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.test_unified import UNIFIED

HELPER = UNIFIED / "memo_once.sh"
WAV = b"RIFF" + b"w" * 5196  # 5,200 bytes is the least the helper counts as speech
HEARD = {"ok": True, "id": "memo-x", "text": "明天买牛奶"}


def warm() -> str:
    return '[ -n "${STUB_WARM:-}" ] && exit 0\n'


STUBS = {
    "lame": warm()
    + """if [ "$1" = --decode ]; then
    cp "$2" "$3"
else
    output=""
    for path do input="$output"; output="$path"; done
    { printf 'ID3'; cat "$input"; } >"$output"
fi
""",
    "date": warm() + 'exec /bin/date "$@"\n',
    # The filesystem of `df -k`'s second line, where the helper reads whether the
    # recordings' folder is on the pen's root filesystem (a knob: /dev/root).
    "df": warm()
    + """echo "Filesystem 1K-blocks Used Available"
echo "$(cat "$STUB_DIR/df.fs" 2>/dev/null || echo /dev/x) 1000 10 409600 /rec"
""",
    # The hub as the test tells it: FAKE_HUB is the probe's code, then ">", then
    # the memo's own. Every request is written down with its headers.
    "curl": warm()
    + """echo "curl $*" >>"$STUB_DIR/calls.log"
out=""
headers=""
url=""
while [ $# -gt 0 ]; do
    case "$1" in
        -o) out="$2" ;;
        -H) headers="$headers\n$2" ;;
        http*) url="$1" ;;
    esac
    shift
done
case "$url" in
    *healthz*) code="${FAKE_HUB%%>*}" ;;
    *) code="${FAKE_HUB#*>}" ;;
esac
[ -n "$headers" ] && printf '%b\n' "$headers" >>"$STUB_DIR/headers.log"
[ -n "$out" ] && cat "$STUB_DIR/reply.json" >"$out" 2>/dev/null
printf '%s' "$code"
""",
}


@pytest.fixture(scope="session")
def stubs(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("memo-stubs")
    for name, body in STUBS.items():
        path = root / name
        path.write_text(f"#!/bin/sh\n{body}", encoding="utf-8")
        path.chmod(0o755)
        subprocess.run([str(path)], env={**os.environ, "STUB_WARM": "1"}, check=True, timeout=60)
    return root


class MemoPen:
    def __init__(self, root: Path, stubs: Path) -> None:
        self.stubs = stubs
        self.rec = root / "recordings"
        self.rec.mkdir()
        self.knobs = root / "knobs"
        self.knobs.mkdir()
        self.work = root / "work"
        self.proc = root / "proc"
        self.proc.mkdir()
        self.vw = root / "vibewand"
        self.vw.mkdir()
        self.memos = root / "memos"
        self.unified = root / "unified"
        self.unified.mkdir()
        # The helpers voice_once.sh calls beside itself: nothing to stop, nothing to say.
        for name in ("stop_speech.sh", "speak_once.sh"):
            (self.unified / name).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            (self.unified / name).chmod(0o755)
        self.env = {
            "PATH": os.defpath,
            "STUB_DIR": str(self.knobs),
            "WORK": str(self.work),
            "PROC": str(self.proc),
            "REC_DIR": str(self.rec),
            "MEMO_DIR": str(self.memos),
            "CURL": str(stubs / "curl"),
            "LAME": str(stubs / "lame"),
            "DATE": str(stubs / "date"),
            "DF": str(stubs / "df"),
            "VW_DIR": str(self.vw),
            "PEN_HUB_CLOUD_ENV": str(root / "absent-cloud.env"),
        }
        self.hub_says(HEARD)

    def start(self) -> dict:
        return self.run("voice-start")

    def hub_says(self, reply: dict) -> None:
        (self.knobs / "reply.json").write_text(json.dumps(reply), encoding="utf-8")

    def at_home(self, hub: str = "http://192.168.50.203:8790") -> None:
        (self.vw / "config.json").write_text(
            json.dumps({"api_url": hub, "api_token": "the-token"}), encoding="utf-8"
        )

    def away(self) -> None:
        (self.vw / "config.json").write_text("{}", encoding="utf-8")

    def run(self, verb: str, hub: str = "200>200", *args: str) -> dict:
        """One call of the helper, as the hook makes it: its one line of JSON."""
        proc = subprocess.run(
            ["sh", str(HELPER), verb, *args],
            env=self.env | {"FAKE_HUB": hub},
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert proc.stderr == "", f"{verb} said on stderr: {proc.stderr}"
        assert proc.stdout.count("\n") == 1 and proc.stdout.endswith("\n"), proc.stdout
        return json.loads(proc.stdout)

    def talk(self) -> None:
        """What voice_once.sh leaves when the button is let go: the WAV, spoken into."""
        self.work.mkdir(exist_ok=True)
        (self.work / "voice.wav").write_bytes(WAV)

    def memo(self, hub: str = "200>200") -> dict:
        """Hold the button, talk, let go."""
        self.talk()
        return self.run("keep", hub=hub)

    def filed(self) -> dict[str, tuple[str, ...]]:
        path = self.rec / "index.tsv"
        rows = (
            [tuple(line.split("\t")) for line in path.read_text().splitlines()]
            if path.is_file()
            else {}
        )
        return {row[0]: row for row in rows}

    def calls(self) -> list[str]:
        path = self.knobs / "calls.log"
        return path.read_text().splitlines() if path.is_file() else []


@pytest.fixture
def pen(tmp_path, stubs, flock_cmd) -> MemoPen:
    pen = MemoPen(tmp_path, stubs)
    pen.env["FLOCK"] = flock_cmd
    return pen


def test_the_helper_is_posix_sh_for_the_pens_busybox_ash():
    subprocess.run(["sh", "-n", str(HELPER)], check=True)


def test_a_memo_is_kept_on_the_pen_before_anything_is_asked_of_the_hub(pen):
    """At home the words still come back at once, and the sound is on the pen too."""
    pen.at_home()

    pen.hub_says({"ok": True, "text": '第一行 "买牛奶"\n第二行'})
    answer = pen.memo()

    assert answer["text"] == '第一行 "买牛奶"\n第二行'
    rows = pen.filed()
    assert len(rows) == 1, rows
    ident, name, start, dur, size = next(iter(rows.values()))
    assert ident.startswith("memo-") and name == f"{ident}.mp3"
    assert start.isdigit() and dur.isdigit() and size == str(len(WAV) + 3), rows
    assert (pen.rec / name).read_bytes() == b"ID3" + WAV, "what lame kept"
    assert not (pen.work / "voice.wav").exists(), "the WAV is not kept twice"


def test_a_memo_is_never_filed_on_the_root_filesystem(pen):
    """The recordings live on /mnt/sdcard (the owner, 2026-12-17). A boot that did
    not mount it leaves that path a folder of the root filesystem, where nothing
    written is seen again once it is mounted: the helper answers no_disk there,
    the WAV stays for the next boot, and the hub is not asked."""
    pen.at_home()
    (pen.knobs / "df.fs").write_text("/dev/root")
    pen.talk()

    assert pen.run("keep") == {"ok": False, "error": "no_disk"}
    assert (pen.work / "voice.wav").read_bytes() == WAV
    assert pen.filed() == {}
    assert pen.calls() == []


def test_a_memo_away_from_home_is_kept_and_says_so(pen):
    pen.away()

    answer = pen.memo(hub="000>000")

    assert answer["ok"] is False and answer["error"] == "offline", answer
    assert answer["id"] == next(iter(pen.filed())), "the page is told what was kept"
    assert len(pen.filed()) == 1
    # The export page of the recorder lists it with the recordings.
    assert not list(pen.rec.glob("*.wav")) and not list(pen.rec.glob("*.part"))


def test_a_kept_memo_is_sent_when_the_page_is_opened_at_home(pen):
    pen.away()
    pen.memo(hub="000>000")
    pen.at_home()

    answer = pen.run("sync", hub="200>200")

    assert answer == {"ok": True, "sent": 1, "failed": 0}, answer
    # Filed once on the pen, and sent under its own id so the hub files it once.
    memo_calls = [c for c in pen.calls() if "voice-memo" in c]
    assert len(memo_calls) == 1, pen.calls()
    assert next(iter(pen.filed())) in memo_calls[0], "the id is the Idempotency-Key"
    assert (pen.rec / f"{next(iter(pen.filed()))}.mp3").is_file(), "the sound stays on the pen"
    headers = (pen.knobs / "headers.log").read_text()
    assert f"Idempotency-Key: {next(iter(pen.filed()))}" in headers, headers


def test_a_memo_that_was_sent_is_not_sent_again(pen):
    pen.at_home()
    pen.memo()
    assert len(pen.calls()) == 2, "the probe and the memo"

    answer = pen.run("sync")

    assert answer == {"ok": True, "sent": 0, "failed": 0}, answer
    # The page's opening asks whether the hub is there; it does not send the memo
    # again, and that is the only call made.
    assert [c for c in pen.calls() if "voice-memo" in c] == [pen.calls()[1]], pen.calls()


def test_a_kept_memo_stays_when_the_hub_does_not_answer(pen):
    pen.away()
    pen.memo(hub="000>000")
    pen.at_home()

    answer = pen.run("sync", hub="200>000")

    assert answer == {"ok": True, "sent": 0, "failed": 1}, answer
    assert len(pen.filed()) == 1, "a memo nobody has is not thrown away"


def test_a_memo_the_hub_heard_nothing_in_is_kept_and_asked_once(pen):
    """The hub's no_speech is an answer: the sound stays on the pen for the owner to
    hear, and the page's next opening does not ask for it a second and third time."""
    pen.at_home()
    pen.hub_says({"ok": False, "text": "", "error": "no_speech"})

    answer = pen.memo()

    assert answer == {"ok": False, "text": "", "error": "no_speech", "id": answer["id"]}, answer
    assert len(pen.filed()) == 1, "nothing heard is not nothing kept"
    assert pen.run("sync") == {"ok": True, "sent": 0, "failed": 0}
    assert len([c for c in pen.calls() if "voice-memo" in c]) == 1, pen.calls()


def test_the_recorders_helper_leaves_the_memo_rows_alone(pen):
    """A memo row has an id the recorder's helper does not name as its own, and its
    counts and its list do not change by it: the two share one table."""
    pen.memo()
    recorder = UNIFIED / "recorder_once.sh"

    def run(verb: str) -> dict:
        proc = subprocess.run(
            ["sh", str(recorder), verb],
            env=pen.env | {"UNIFIED": str(pen.unified)},
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.stderr == "", proc.stderr
        return json.loads(proc.stdout)

    state = run("rec-state")
    assert state["ok"] is True and state["count"] == 0 and state["bytes"] == 0, state
    listed = run("rec-list")
    assert listed["count"] == 0 and listed["recordings"] == [], listed
    assert len(pen.filed()) == 1, "and the memo is still there"


# The page: what a child sees and taps, and what it asks of the pen.

MEMO_PAGE = (UNIFIED / "MemoPage.qml").read_text(encoding="utf-8")


def test_the_page_shows_the_sound_is_kept_when_the_hub_is_not_there():
    """“没有连上家里服务器，速记要在家里的网络保存” was the whole answer away from
    home. The sound is on the pen now, and the page says so."""
    for shown in ["记在笔上了", "传到手机"]:
        assert shown in MEMO_PAGE, shown
    assert "速记要在家里的网络保存" not in MEMO_PAGE


def test_the_page_offers_the_recorders_share_and_asks_for_what_is_kept():
    # The same two verbs the recorder's page uses: one server, one address.
    assert '"rec-share-on"' in MEMO_PAGE and '"rec-share-off"' in MEMO_PAGE
    # Opening the page has the hub hear what it has not heard yet.
    assert '"rec-memo-sync-start"' in MEMO_PAGE and "Component.onCompleted" in MEMO_PAGE
    assert "memo.refresh()" in MEMO_PAGE


def test_the_say_button_still_takes_the_whole_width_of_a_finger():
    """The say button gives up half its width to 传到手机 and keeps its height: a
    finger holds it down, and 44 is the least a thing to be tapped is high."""
    import re

    say = re.search(
        r"Rectangle \{\n        x: 8\n        y: (\d+)\n"
        r"        width: (\d+)\n        height: (\d+)",
        MEMO_PAGE,
    )
    assert say, "the say button"
    y, width, height = (int(n) for n in say.groups())
    assert height >= 44 and width >= 140, (y, width, height)


def test_state_says_how_many_are_kept_waiting_and_whether_the_share_is_on(pen):
    pen.memo(hub="000>000")
    (pen.knobs / "wlan.ip").write_text("10.148.7.137")
    share = pen.unified / "recorder_once.sh"
    shutil.copy(UNIFIED / "recorder_once.sh", share)
    for name in ("iw", "ip", "pidof", "sharehttpd"):
        (pen.unified / name).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (pen.unified / name).chmod(0o755)
    pen.env |= {
        "IPCMD": str(pen.unified / "ip"),
        "IW": str(pen.unified / "iw"),
        "PIDOF": str(pen.unified / "pidof"),
        "SHAREHTTPD": str(pen.unified / "sharehttpd"),
    }

    state = pen.run("state")

    assert state["ok"] is True and state["count"] == 1, state
    assert state["waiting"] == 1, "the hub has not heard it"
    # The recorder's helper answers for the share server: here it finds no Wi-Fi
    # address, which is what the page then tells the child.
    assert state["share"]["on"] is False, state
    assert "url" not in state["share"]
