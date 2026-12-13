"""The lookup log on one append-only JSONL file, and the two lists the owner's
backend reads from it: the word book and the history (docs/brief.md R5).

A lookup happens in the pen's stock app, where the pen cannot reach the hub
(wand-protocol §1). Two doors post batches here. `/api/lookups` takes records
as they are, and a batch is whole or nothing: one record that is not a lookup
refuses the rest with it. `/api/pen/lookups` takes the pen's own rows and
never refuses a batch, because the pen moves its sync cursor only on a 200.
The id is the sender's own, and a line whose id is already in the file is
never written again, so a batch can be posted as often as a crash makes it
necessary.

File shape: one JSON object per line, oldest line first —
`{"id": ..., "kind": ..., "text": ..., "detail": ..., "looked_up_at": ...,
"source": ...}`, with `looked_up_at` an ISO 8601 time that carries its offset.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

log = logging.getLogger(__name__)

LookupKind = Literal["word", "sentence"]


@dataclass(frozen=True, kw_only=True, slots=True)
class Lookup:
    """One scan the pen looked up. `text` is what was scanned."""

    id: str
    kind: LookupKind
    text: str
    detail: str
    looked_up_at: datetime
    source: str


@dataclass(frozen=True, kw_only=True, slots=True)
class Word:
    """One text of the word book: every lookup of it, folded. `id` is its newest lookup's."""

    id: str
    text: str
    detail: str
    first_seen: datetime
    last_seen: datetime
    times: int


class JsonlLookupStore:
    """Appends every lookup as one line and lists the log without changing it."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._by_id: dict[str, Lookup] = {}
        self._loaded = False

    async def load(self) -> None:
        """Read the lines already on disk. Safe to call more than once."""
        self._ensure_loaded()

    async def add_many(self, lookups: Sequence[Lookup]) -> tuple[int, int]:
        """Append the lookups whose id is not in the log yet. Answers (added, known)."""
        self._ensure_loaded()
        seen = set(self._by_id)
        fresh: list[Lookup] = []
        for lookup in lookups:
            if lookup.id in seen:
                continue
            seen.add(lookup.id)
            fresh.append(lookup)
        if fresh:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as file:
                file.writelines(_lookup_line(lookup) + "\n" for lookup in fresh)
        # Indexed only once the file has them. A write that fails must not
        # leave the hub remembering lookups it would then refuse as known.
        for lookup in fresh:
            self._by_id[lookup.id] = lookup
        return len(fresh), len(lookups) - len(fresh)

    async def history(self, q: str = "") -> Sequence[Lookup]:
        """Every lookup, newest first, that has `q` in its text or its detail."""
        self._ensure_loaded()
        scans = _newest_first(self._by_id.values())
        return [lookup for lookup in scans if _has(q, lookup.text, lookup.detail)]

    async def words(self, q: str = "") -> Sequence[Word]:
        """The word book: every scanned word once, newest first. Sentences are not in it."""
        self._ensure_loaded()
        book = _word_book(self._by_id.values())
        return [word for word in book if _has(q, word.text, word.detail)]

    async def find(self, lookup_id: str) -> Lookup | None:
        self._ensure_loaded()
        return self._by_id.get(lookup_id)

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        try:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return
        except OSError:
            log.warning("lookup store: cannot read %s", self._path, exc_info=True)
            return
        for line in lines:
            lookup = _decode(line)
            if lookup is not None:
                # The first line with an id wins, as it does when a batch is posted twice.
                self._by_id.setdefault(lookup.id, lookup)


def lookups_from_json(payload: object) -> list[Lookup]:
    """The records of a `POST /api/lookups` batch, or ValueError naming the first bad one."""
    if not isinstance(payload, dict) or not isinstance(payload.get("lookups"), list):
        raise ValueError('the body needs a "lookups" array')
    return [_lookup(raw, index) for index, raw in enumerate(payload["lookups"])]


def _lookup(raw: object, index: int) -> Lookup:
    try:
        return _one_lookup(raw)
    except ValueError as problem:
        raise ValueError(f"lookups[{index}] {problem}") from None


def _one_lookup(raw: object) -> Lookup:
    if not isinstance(raw, dict):
        raise ValueError("is not an object")
    identity = _text(raw, "id")
    kind = raw.get("kind")
    if kind not in ("word", "sentence"):
        raise ValueError('needs kind "word" or "sentence"')
    text = _text(raw, "text")
    detail = raw.get("detail", "")
    if not isinstance(detail, str):
        raise ValueError("has a detail that is not a string")
    return Lookup(
        id=identity,
        kind=kind,
        text=text,
        detail=detail.strip(),
        looked_up_at=_moment(raw.get("looked_up_at")),
        source=_text(raw, "source"),
    )


def pen_lookups_from_json(payload: object) -> tuple[list[Lookup], int]:
    """The records of a `POST /api/pen/lookups` batch, and the number of its
    rows that could not become one. Raises ValueError when the body is not a
    batch at all.

    A row is what pen-scripts/sync_lookups.sh reads out of the pen's history
    table: `pen_id`, `at`, `display`, and `result`, the app's lookup result or
    null. The pen moves its cursor only once the hub answers 200, so a row
    that fails here is left out and logged, and never holds back the rows
    after it.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("lookups"), list):
        raise ValueError('the body needs a "lookups" array')
    lookups: list[Lookup] = []
    skipped = 0
    for row in payload["lookups"]:
        try:
            lookups.append(_pen_lookup(row))
        except Exception:
            skipped += 1
            log.warning("pen lookups: a row is left out: %.300r", row, exc_info=True)
    return lookups, skipped


def _pen_lookup(row: object) -> Lookup:
    """One row of the pen's history table. Its id is the pen's row id with the
    time the pen wrote, so a lookup is told from an older row with the same id."""
    if not isinstance(row, dict):
        raise ValueError("is not an object")
    result = row.get("result")
    if result is not None and not isinstance(result, dict):
        raise ValueError("has a result that is not an object")
    pen_id = row.get("pen_id")
    if isinstance(pen_id, bool) or not isinstance(pen_id, int):
        raise ValueError("needs pen_id as a whole number")
    text = _text(row, "display")
    at = row.get("at")
    return Lookup(
        id=f"history:{pen_id}:{at}",
        kind="sentence" if (result or {}).get("type") == "sentence" else "word",
        text=text,
        detail=_pen_detail(result, text),
        looked_up_at=_moment(at),
        source="stock-app",
    )


def _pen_detail(result: dict[str, Any] | None, display: str) -> str:
    """What the pen showed for the scan. No phonetics: the pen's font lacks
    those glyphs, and it reads a word's detail aloud."""
    translation = (result or {}).get("translation")
    if isinstance(translation, str) and translation != display:
        return translation.strip()
    return "；".join(_meanings(result))


def _meanings(result: dict[str, Any] | None) -> Iterator[str]:
    for entry in _dicts((result or {}).get("data")):
        for block in _dicts(entry.get("content")):
            for sense in _dicts(block.get("usual")):
                pos = sense.get("pos")
                lead = f"{pos.strip()} " if isinstance(pos, str) and pos.strip() else ""
                for value in _strings(sense.get("values")):
                    if value := value.strip():
                        yield lead + value


def _dicts(value: object) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _strings(value: object) -> list[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _text(raw: dict[str, Any], name: str) -> str:
    value = raw.get(name)
    if isinstance(value, str) and (clean := value.strip()):
        return clean
    raise ValueError(f"needs a non-empty {name} string")


def _moment(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("needs looked_up_at as an ISO 8601 string")
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError("has a looked_up_at that is not ISO 8601") from None
    if moment.tzinfo is not None:
        return moment
    # The pen writes a lookup's time as its own wall-clock, with no offset,
    # and the hub is in the same house. Reading it as the hub's local time
    # also gives it the offset the log needs to sort by comparing its times.
    return moment.astimezone()


def _newest_first(lookups: Iterable[Lookup]) -> list[Lookup]:
    # A batch can carry scans older than the batch before it, so the order of
    # the lines is not the order the scans happened in. Of two scans at one
    # time, the one that arrived later comes first.
    def rank(arrival: tuple[int, Lookup]) -> tuple[datetime, int]:
        index, lookup = arrival
        return lookup.looked_up_at, index

    return [lookup for _, lookup in sorted(enumerate(lookups), key=rank, reverse=True)]


def _word_book(lookups: Iterable[Lookup]) -> list[Word]:
    entries: dict[str, Word] = {}
    # Newest first, so the first lookup met for a text is the one shown.
    for lookup in _newest_first(lookup for lookup in lookups if lookup.kind == "word"):
        key = lookup.text.casefold()
        if key in entries:
            entries[key] = replace(
                entries[key], first_seen=lookup.looked_up_at, times=entries[key].times + 1
            )
        else:
            entries[key] = Word(
                id=lookup.id,
                text=lookup.text,
                detail=lookup.detail,
                first_seen=lookup.looked_up_at,
                last_seen=lookup.looked_up_at,
                times=1,
            )
    # A dict keeps its insertion order, which is the order of each text's newest lookup.
    return list(entries.values())


def _has(q: str, *fields: str) -> bool:
    needle = q.casefold()
    return not needle or any(needle in field.casefold() for field in fields)


def _lookup_line(lookup: Lookup) -> str:
    return json.dumps(
        {
            "id": lookup.id,
            "kind": lookup.kind,
            "text": lookup.text,
            "detail": lookup.detail,
            "looked_up_at": lookup.looked_up_at.isoformat(),
            "source": lookup.source,
        },
        ensure_ascii=False,
    )


def _decode(line: str) -> Lookup | None:
    try:
        raw: dict[str, Any] = json.loads(line)
        return Lookup(
            id=raw["id"],
            kind=raw["kind"],
            text=raw["text"],
            detail=raw["detail"],
            looked_up_at=datetime.fromisoformat(raw["looked_up_at"]),
            source=raw["source"],
        )
    except (ValueError, KeyError, TypeError):
        log.warning("lookup store: skipping a line that does not decode")
        return None
