"""The MemoStore port on one append-only JSONL file.

File shape: one JSON object per line, oldest line first —
`{"id": ..., "text": ..., "source": ..., "created_at": <ISO 8601 UTC>}`.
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
    """Appends every memo as one line and lists them newest first."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._memos: list[Memo] = []
        self._loaded = False

    async def load(self) -> None:
        """Read the lines already on disk. Safe to call more than once."""
        self._ensure_loaded()

    async def add(self, text: str, *, source: str, key: str | None = None) -> Memo:
        self._ensure_loaded()
        if key:
            # The pen files a memo under its recording's id, so one it kept while
            # it was away is filed once, however many times it is sent.
            for memo in reversed(self._memos):
                if memo.id == key:
                    return memo
        memo = Memo(id=key or uuid4().hex, text=text, source=source, created_at=datetime.now(UTC))
        line = json.dumps(_memo_line(memo), ensure_ascii=False)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")
        self._memos.append(memo)
        return memo

    async def recent(self, limit: int = 20) -> Sequence[Memo]:
        self._ensure_loaded()
        if limit <= 0:
            return []
        return list(reversed(self._memos[-limit:]))

    async def matching(self, q: str = "") -> Sequence[Memo]:
        """Every memo, newest first, that has `q` in its text."""
        self._ensure_loaded()
        needle = q.casefold()
        return [
            memo for memo in reversed(self._memos) if not needle or needle in memo.text.casefold()
        ]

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
