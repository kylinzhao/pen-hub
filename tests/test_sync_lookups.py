"""pen-scripts/sync_lookups.sh: what the hub receives when the pen ships its lookups.

The script is written for the pen, with POSIX sh and the pen's own sqlite3 and
curl. It runs here unchanged except for its four path constants, under the
Mac's sh, against a SQLite file built like the factory app's and a stub hub.
"""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "pen-scripts" / "sync_lookups.sh"
CREATE = """create table history_table (
    id INTEGER PRIMARY KEY autoincrement, userId TEXT, display TEXT, content TEXT,
    description TEXT, createTime TEXT, lastModifyTime TEXT, extraIntParam1 INT,
    extraIntParam2 INT, extraIntParam3 INT, extraStrParam1 TEXT, extraStrParam2 TEXT,
    extraStrParam3 TEXT)"""
INSERT = (
    "insert into history_table values "
    "(null, 'tempUser', ?, '', ?, ?, ?, -100, -100, -100, '', '', '')"
)


class Hub(BaseHTTPRequestHandler):
    """The hub's door as far as the script can tell: it keeps what is posted."""

    bodies: list[dict] = []
    tokens: list[str] = []

    def do_POST(self) -> None:
        size = int(self.headers["Content-Length"])
        Hub.bodies.append(json.loads(self.rfile.read(size)))
        Hub.tokens.append(self.headers.get("Authorization", ""))
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, format: str, *args: object) -> None:
        pass


def database(path: Path, words: list[str]) -> None:
    """A lookup history as the factory app writes it, one row per word."""
    with sqlite3.connect(path) as db:
        db.execute(CREATE)
        for n, word in enumerate(words, 1):
            at = f"2026-12-14 00:{n:02d}:00"
            description = json.dumps({"origin": word, "translation": f"译 {word}"})
            db.execute(INSERT, (word, description, at, at))


@pytest.fixture
async def pen(tmp_path: Path) -> Callable[[Path], tuple[list[dict], list[str]]]:
    """Run the script against a database; return what the hub was posted and with which token."""
    hub = HTTPServer(("127.0.0.1", 0), Hub)
    threading.Thread(target=hub.serve_forever, daemon=True).start()
    wand = tmp_path / "vibewand"
    wand.mkdir()
    (wand / "config.json").write_text(
        json.dumps({"api_url": f"http://127.0.0.1:{hub.server_port}/", "api_token": "t0k"})
    )
    script = tmp_path / "sync.sh"
    text = SCRIPT.read_text()
    for name, value in (
        ("VW_DIR", wand),
        ("DB", tmp_path / "dictpen-DATA.db"),
        ("CURSOR", wand / "lookup_sync.cursor"),
        ("WORK", tmp_path / "work"),
    ):
        text, replaced = re.subn(rf"^{name}=.*$", f"{name}={value}", text, flags=re.MULTILINE)
        assert replaced == 1, name
    script.write_text(text)

    def run(db: Path) -> tuple[list[dict], list[str]]:
        Hub.bodies, Hub.tokens = [], []
        subprocess.run(["sh", str(script)], check=True, capture_output=True, timeout=60)
        return Hub.bodies, Hub.tokens

    yield run
    hub.shutdown()


def displays(posted: list[dict]) -> list[list[str]]:
    return [[row["display"] for row in body["lookups"]] for body in posted]


async def test_each_row_is_posted_once_with_the_token(pen, tmp_path):
    db = tmp_path / "dictpen-DATA.db"
    database(db, ["apple", "banana", "cat"])

    first, tokens = pen(db)
    again, _ = pen(db)

    assert displays(first) == [["apple", "banana", "cat"]]
    assert first[0]["lookups"][0]["result"]["translation"] == "译 apple"
    assert tokens == ["Bearer t0k"]
    assert (tmp_path / "vibewand" / "lookup_sync.cursor").read_text().strip() == "3"
    assert again == []


async def test_a_new_database_file_is_synced_from_its_first_row(pen, tmp_path):
    db = tmp_path / "dictpen-DATA.db"
    database(db, [f"word{n}" for n in range(12)])
    assert len(pen(db)[0]) == 1

    # A replaced or reset database numbers its rows from 1 again.
    db.unlink()
    database(db, ["dog", "egg", "fish"])

    assert displays(pen(db)[0]) == [["dog", "egg", "fish"]]
    assert (tmp_path / "vibewand" / "lookup_sync.cursor").read_text().strip() == "3"
