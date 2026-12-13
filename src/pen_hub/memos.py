"""The MemoStore port on one append-only JSONL file.

File shape: one JSON object per line, oldest line first —
`{"id": ..., "text": ..., "source": ..., "created_at": <ISO 8601 UTC>}`.

Ownership: this store is the only writer of the file, and the hub touches it
only from the event loop, so there are no locks. Each `add` is one small
append on the loop thread; the whole file is read once, at `load()` (the hub
calls it at start) or lazily on first use, so a memo survives a restart by
construction. `recent` returns newest first. A line that does not decode is
skipped, so a torn write never takes the store down.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from pen_hub.ports import Memo

log = logging.getLogger(__name__)


class JsonlMemoStore:
    """Appends every memo as one line and remembers them in file order."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._memos: list[Memo] = []  # oldest first, mirrors the file
        self._loaded = False

    async def load(self) -> None:
        """Read the lines already on disk. Safe to call more than once."""
        self._ensure_loaded()

    async def add(self, text: str, *, source: str) -> Memo:
        self._ensure_loaded()
        memo = Memo(id=uuid4().hex, text=text, source=source, created_at=datetime.now(UTC))
        self._memos.append(memo)
        line = json.dumps(_memo_line(memo), ensure_ascii=False)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")
        return memo

    async def recent(self, limit: int = 20) -> Sequence[Memo]:
        self._ensure_loaded()
        if limit <= 0:
            return []
        return list(reversed(self._memos[-limit:]))

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        try:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return
        except OSError:
            log.warning("memo store: cannot read %s", self._path, exc_info=True)
            return
        for line in lines:
            memo = _decode(line)
            if memo is not None:
                self._memos.append(memo)


def _memo_line(memo: Memo) -> dict[str, str]:
    return {
        "id": memo.id,
        "text": memo.text,
        "source": memo.source,
        "created_at": memo.created_at.isoformat(),
    }


def _decode(line: str) -> Memo | None:
    try:
        raw: dict[str, Any] = json.loads(line)
        return Memo(
            id=raw["id"],
            text=raw["text"],
            source=raw["source"],
            created_at=datetime.fromisoformat(raw["created_at"]),
        )
    except (ValueError, KeyError, TypeError):
        log.warning("memo store: skipping a line that does not decode")
        return None
