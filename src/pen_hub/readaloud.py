"""Every text pushed to the pen through `POST /api/speak`, on one append-only JSONL file.

The pen's 朗读 page lists these and reads one of them again (docs/brief.md
R7), and the owner's backend shows them.

File shape: one JSON object per line, oldest line first —
`{"id": ..., "text": ..., "created_at": <ISO 8601 UTC>}`.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

log = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True, slots=True)
class ReadAloud:
    id: str
    text: str
    created_at: datetime


class JsonlReadAloudStore:
    """Appends every read-aloud as one line and lists them newest first."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._items: list[ReadAloud] = []
        self._loaded = False

    async def load(self) -> None:
        """Read the lines already on disk. Safe to call more than once."""
        self._ensure_loaded()

    async def add(self, text: str) -> ReadAloud:
        self._ensure_loaded()
        item = ReadAloud(id=uuid4().hex, text=text, created_at=datetime.now(UTC))
        line = json.dumps(_read_aloud_line(item), ensure_ascii=False)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as file:
            file.write(line + "\n")
        self._items.append(item)
        return item

    async def recent(self) -> Sequence[ReadAloud]:
        """Every read-aloud, newest first."""
        self._ensure_loaded()
        return list(reversed(self._items))

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        try:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return
        except OSError:
            log.warning("read-aloud store: cannot read %s", self._path, exc_info=True)
            return
        for line in lines:
            item = _decode(line)
            if item is not None:
                self._items.append(item)


def _read_aloud_line(item: ReadAloud) -> dict[str, str]:
    return {
        "id": item.id,
        "text": item.text,
        "created_at": item.created_at.isoformat(),
    }


def _decode(line: str) -> ReadAloud | None:
    try:
        raw: dict[str, Any] = json.loads(line)
        return ReadAloud(
            id=raw["id"],
            text=raw["text"],
            created_at=datetime.fromisoformat(raw["created_at"]),
        )
    except (ValueError, KeyError, TypeError):
        log.warning("read-aloud store: skipping a line that does not decode")
        return None
