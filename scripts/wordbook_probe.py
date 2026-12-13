"""Print the lookup history and word book of a factory-app database as JSON lines.

The stock app keeps both in one SQLite file, `/userdata/databases/dictpen-DATA.db`
on the pen: `history_table` (every lookup, at most 30 rows) and `words_table`
(the words the child starred). This reads a copy of that file. Never run it on
the pen itself.

Usage:
    python3 scripts/wordbook_probe.py /path/to/dictpen-DATA.db

One JSON object per row on stdout: history_table first, then words_table, each
ordered by createTime then id. The keys are the schema's column names. `parsed`
holds what could be read out of `description` (the lookup result JSON), and
`in_wordbook` is true when the same `display` is in words_table. A count summary
goes to stderr.

The file is opened read-only. A non-empty rollback journal beside it means an
interrupted write. Copy the database and the journal together, open that copy
once with a normal SQLite connection so the journal is rolled back, then run
this on the copy.
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import sys

TABLES = {
    "history_table": "id userId display content description createTime lastModifyTime",
    "words_table": (
        "id userId type display content description createTime wordId uploadState lastModifyTime"
    ),
}
PHONETIC_KEYS = ("type", "text", "filename", "pinyin", "shengdiao")


def connect(path: pathlib.Path) -> sqlite3.Connection:
    try:
        with path.open("rb") as fh:
            magic = fh.read(16)
    except OSError as error:
        raise SystemExit(str(error)) from None
    if magic != b"SQLite format 3\x00":
        raise SystemExit(f"{path} is not an SQLite database")
    journal = path.with_name(path.name + "-journal")
    if journal.exists() and journal.stat().st_size:
        raise SystemExit(f"{journal} is a rollback journal: roll it back on a writable copy first")
    return sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)


def read(conn: sqlite3.Connection, table: str, columns: list[str]) -> list[dict]:
    sql = f"SELECT {', '.join(columns)} FROM {table} ORDER BY createTime, id"
    return [dict(row) for row in conn.execute(sql)]


def head(entry: object) -> dict:
    """The first content block of one `data` entry, or an empty dict."""
    content = entry.get("content") if isinstance(entry, dict) else None
    if isinstance(content, list) and content and isinstance(content[0], dict):
        return content[0]
    return {}


def parse(description: str, display: str) -> dict | None:
    """Read the fields the result pages use out of one lookup result."""
    try:
        doc = json.loads(description)
    except ValueError:
        return None
    if not isinstance(doc, dict):
        return None
    data = doc.get("data")
    entries = [d for d in data if isinstance(d, dict)] if isinstance(data, list) else []
    content = next((head(d) for d in entries if d.get("value") == display), None)
    if content is None:
        content = head(entries[0]) if entries else {}
    usual = content.get("usual")
    phonetic = content.get("phonetic")
    return {
        "language": doc.get("language"),
        "kind": doc.get("type"),
        "translation": doc.get("translation"),
        "meanings": [
            {"pos": u.get("pos"), "value": (u["values"] or [None])[0]}
            for u in (usual if isinstance(usual, list) else [])
            if isinstance(u, dict) and isinstance(u.get("values"), list)
        ],
        "phonetic": [
            {key: p[key] for key in PHONETIC_KEYS if key in p}
            for p in (phonetic if isinstance(phonetic, list) else [])
            if isinstance(p, dict)
        ],
    }


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    conn = connect(pathlib.Path(sys.argv[1]).resolve())
    conn.row_factory = sqlite3.Row
    try:
        rows = {table: read(conn, table, columns.split()) for table, columns in TABLES.items()}
    except sqlite3.OperationalError as error:
        names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        raise SystemExit(f"{error}. Tables in the file: {', '.join(names) or 'none'}") from None
    starred = {row["display"] for row in rows["words_table"]}
    for table, found in rows.items():
        for row in found:
            row["table"] = table.removesuffix("_table")
            row["in_wordbook"] = row["display"] in starred
            row["parsed"] = parse(row["description"], row["display"])
            print(json.dumps(row, ensure_ascii=False))
    print(
        ", ".join(f"{table}: {len(found)} rows" for table, found in rows.items()),
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
