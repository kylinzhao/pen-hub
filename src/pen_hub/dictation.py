"""Every mark of every 听写 round, as the pen posts them, on one append-only JSONL
file (docs/research/dictation.md sections 2.5, 3 and 4.1).

The pen reads a word on a timer, the child writes the English on paper, and
when the round is over taps 对了 or 错了 for each word. The mark is the child's
own: the backend shows it and does not call it a score. A round's marks are
published once, and the pen keeps them in its `results.jsonl` until the hub
has taken them.

A line is taken when it is whole, and a line the store already has is taken
too: the pen moves its cursor only over the lines the hub names, and a batch
is never refused as a whole, or it would be posted again for good.

File shape: one JSON object per line, oldest line first, never rewritten —
`{"id", "at", "source", "scope", "mode", "gap", "round", "of", "hint", "text",
"ok"}`.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pen_hub.wordbooks import MAX_TEXT_CHARS, JsonlWordBookStore

log = logging.getLogger(__name__)

# Section 4.1: an id of at most 80 characters. A session's id, its round and
# the word's place (section 2.5) come to 29.
MAX_ID_CHARS = 80
# A scope is one of today, 3d, 7d, r50 and r100 (section 2.2). A round of 错词
# or of a book names none, so whatever short word the pen sends is shown as is.
MAX_SCOPE_CHARS = 16
# A round is told by its marks' ids: a session's id, the round's number and the
# word's place, with a hyphen between (dict_once.sh, keep_marks). An id is kept
# exactly as it came, of whatever shape, so the numbers are matched with this
# and not with isdigit: "²" passes that and fails int (2026-12-17).
_ROUND = re.compile(r"(?P<sid>.*)-(?P<round>[0-9]+)-(?P<place>[0-9]+)")


@dataclass(frozen=True, kw_only=True, slots=True)
class Mark:
    """One word of one round, as the child marked it. `id` is the session's id,
    the round and the word's place. `of` is how many words the round held, so a
    round ended early is shown as what it was. `source` is `words`, `wrong` or
    `book:<id>`."""

    id: str
    at: datetime
    source: str
    scope: str
    mode: str
    gap: int
    round: int
    of: int
    hint: bool
    text: str
    ok: bool


@dataclass(frozen=True, kw_only=True, slots=True)
class Rejected:
    """A line the store did not take, and why. `id` is empty when the line has none."""

    id: str
    error: str


@dataclass(frozen=True, kw_only=True, slots=True)
class Batch:
    """What became of the lines of one POST: every line is in `taken`, written
    now or found there already, or in `rejected`. `added` counts those written."""

    taken: list[str]
    rejected: list[Rejected]
    added: int


@dataclass(frozen=True, kw_only=True, slots=True)
class Tally:
    """One word across every source, spelled as its newest mark spells it."""

    text: str
    right: int
    wrong: int


@dataclass(frozen=True, kw_only=True, slots=True)
class Round:
    """One round as its marks leave it: when its first word was marked, how many
    words it held, how many were marked, and how many of those were right."""

    at: datetime
    source: str
    scope: str
    mode: str
    of: int
    marked: int
    right: int
    hinted: int


@dataclass(frozen=True, kw_only=True, slots=True)
class Source:
    """One source (生词本, 错词, or a book) over every round of it."""

    source: str
    rounds: int
    marked: int
    right: int


def marks_of(payload: object) -> list[object]:
    """The lines of a `POST /api/pen/dictation/results` batch, each still unread.
    Raises ValueError when the body is not a batch at all.

    The design names the route and its answer and not the key of its body, so
    the lines are taken under `marks`, under `results` (the name of the pen's
    own file), or as the whole body.
    """
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("marks", "results"):
            if isinstance(payload.get(key), list):
                return payload[key]
    raise ValueError('the body needs a "marks" array')


class JsonlMarkStore:
    """Appends every mark as one line and lists them newest first.

    `books` is the hub's word books. A line whose `source` names a book is
    refused while the hub does not have that book; a mark already in the log
    stays though its book is deleted after, because the child did mark it.
    """

    def __init__(self, path: str | Path, *, books: JsonlWordBookStore | None = None) -> None:
        self._path = Path(path)
        self._books = books
        self._by_id: dict[str, Mark] = {}
        self._loaded = False

    async def load(self) -> None:
        """Read the lines already on disk. Safe to call more than once."""
        self._ensure_loaded()

    async def add_many(self, lines: Sequence[object]) -> Batch:
        """Take the lines of a batch one by one. Each is written, or found in the
        log already, and so taken; or refused, with a reason. A refused line
        never holds back the rest."""
        self._ensure_loaded()
        # The books the hub has, read once for the whole batch.
        known = {book.id for book in await self._books.list()} if self._books is not None else set()
        taken: list[str] = []
        rejected: list[Rejected] = []
        fresh: list[Mark] = []
        seen = set(self._by_id)
        for line in lines:
            named = _named(line)
            # A line the log already has is taken again before anything else is
            # asked of it: its book may be gone since, and the mark stays.
            if named and named in seen:
                taken.append(named)
                continue
            try:
                mark = _one(line, known.__contains__)
            except ValueError as problem:
                rejected.append(Rejected(id=named, error=str(problem)))
                continue
            seen.add(mark.id)
            fresh.append(mark)
            taken.append(mark.id)
        if fresh:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as file:
                file.writelines(_mark_line(mark) + "\n" for mark in fresh)
        # Indexed only once the file has them: a write that fails must not leave
        # the hub remembering marks it would then call known.
        for mark in fresh:
            self._by_id[mark.id] = mark
        return Batch(taken=taken, rejected=rejected, added=len(fresh))

    async def recent(self) -> Sequence[Mark]:
        """Every mark, newest first."""
        self._ensure_loaded()
        return _newest_first(self._by_id.values())

    async def matching(self, q: str = "") -> Sequence[Mark]:
        """Every mark, newest first, whose word has `q` in it."""
        needle = q.casefold()
        return [
            mark for mark in await self.recent() if not needle or needle in mark.text.casefold()
        ]

    async def by_word(self) -> Sequence[Tally]:
        """Every word once, in the order of its newest mark, with how many of its
        marks were right and how many wrong. Two spellings that fold to the same
        lower case are one word (section 2.1)."""
        words: dict[str, Tally] = {}
        for mark in await self.recent():
            key = mark.text.casefold()
            tally = words.get(key, Tally(text=mark.text, right=0, wrong=0))
            words[key] = Tally(
                text=tally.text,
                right=tally.right + int(mark.ok),
                wrong=tally.wrong + int(not mark.ok),
            )
        return list(words.values())

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        try:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return
        except OSError:
            log.warning("mark store: cannot read %s", self._path, exc_info=True)
            return
        for line in lines:
            mark = _decode(line)
            if mark is not None:
                # The first line with an id wins, as it does when a batch is posted twice.
                self._by_id.setdefault(mark.id, mark)


def rounds_of(marks: Iterable[Mark]) -> list[Round]:
    """The rounds in `marks`, newest first. A round is told by its marks' ids,
    the session's id and the round's number (section 2.5); a mark whose id is
    not of that shape is a round of its own."""
    groups: dict[tuple[str, int], list[Mark]] = {}
    for mark in marks:
        groups.setdefault(_round_key(mark), []).append(mark)
    rounds = [
        Round(
            at=min(mark.at for mark in group),
            source=group[0].source,
            scope=group[0].scope,
            mode=group[0].mode,
            of=max(mark.of for mark in group),
            marked=len(group),
            right=sum(int(mark.ok) for mark in group),
            hinted=sum(int(mark.hint) for mark in group),
        )
        for group in groups.values()
    ]
    return sorted(rounds, key=lambda round_: round_.at, reverse=True)


def by_source(marks: Iterable[Mark]) -> list[Source]:
    """Every source in `marks`, in the order of its newest mark: how many rounds
    of it were marked, how many words, and how many of those were right."""
    rounds: dict[str, set[tuple[str, int]]] = {}
    counted: dict[str, list[int]] = {}
    for mark in marks:
        rounds.setdefault(mark.source, set()).add(_round_key(mark))
        counts = counted.setdefault(mark.source, [0, 0])
        counts[0] += 1
        counts[1] += int(mark.ok)
    return [
        Source(source=source, rounds=len(rounds[source]), marked=marked, right=right)
        for source, (marked, right) in counted.items()
    ]


def _round_key(mark: Mark) -> tuple[str, int]:
    found = _ROUND.fullmatch(mark.id)
    if found is None:
        return mark.id, 0
    return found["sid"], int(found["round"])


def _one(raw: object, known_book: Callable[[str], bool]) -> Mark:
    """One line of a batch as a mark. Raises ValueError naming what is wrong."""
    if not isinstance(raw, dict):
        raise ValueError("is not an object")
    identity = raw.get("id")
    if not isinstance(identity, str) or not identity.strip():
        raise ValueError('needs a non-empty "id" string')
    if len(identity) > MAX_ID_CHARS:
        raise ValueError(f'has an "id" longer than {MAX_ID_CHARS} characters')
    _writable(identity)
    text = raw.get("text")
    if not isinstance(text, str) or not (text := text.strip()):
        raise ValueError('needs a non-empty "text" string')
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError(f'has a "text" longer than {MAX_TEXT_CHARS} characters')
    _writable(text)
    ok = raw.get("ok")
    if not isinstance(ok, bool):
        raise ValueError('needs "ok" as true or false')
    source = raw.get("source")
    of_a_book = isinstance(source, str) and source.startswith("book:") and known_book(source[5:])
    if source not in ("words", "wrong") and not of_a_book:
        raise ValueError(
            'needs "source" to be "words", "wrong" or "book:<id>" of a word book the hub has'
        )
    mode = raw.get("mode")
    if mode not in ("en", "zh"):
        raise ValueError('needs "mode" to be "en" or "zh"')
    scope = raw.get("scope")
    if not isinstance(scope, str) or len(scope := scope.strip()) > MAX_SCOPE_CHARS:
        raise ValueError(f'needs "scope" as a string of at most {MAX_SCOPE_CHARS} characters')
    _writable(scope)
    hint = raw.get("hint")
    if not isinstance(hint, bool):
        raise ValueError('needs "hint" as true or false')
    # The id is kept exactly as it came. The pen finds its own line in the
    # answer by this very string (dict_once.sh matches on it), so it is named
    # in `taken` and `rejected` as it was sent, and stored the same way.
    return Mark(
        id=identity,
        at=_moment(raw.get("at")),
        source=source,
        scope=scope,
        mode=mode,
        gap=_count(raw, "gap"),
        round=_count(raw, "round"),
        of=_count(raw, "of"),
        hint=hint,
        text=text,
        ok=ok,
    )


def _writable(text: str) -> None:
    """A string that can be written to the log as it is. JSON may carry a lone
    surrogate, which no file can hold; such a line is refused, not the batch."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("has a character that cannot be written") from None


def _count(raw: dict[str, object], name: str) -> int:
    value = raw.get(name)
    # A bool is an int in Python, and true is not a count.
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f'needs "{name}" as a whole number of 1 or more')
    return value


def _moment(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError('needs "at" as an ISO 8601 string')
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError('has an "at" that is not ISO 8601') from None
    if moment.tzinfo is not None:
        return moment
    # The pen writes a mark's time as its own wall-clock, with no offset, and
    # the hub is in the same house (records.py, `_moment`).
    return moment.astimezone()


def _named(line: object) -> str:
    """The id a refused line carried, as it came, for the pen to find it by; ""
    when the line has none or it is not a string."""
    if isinstance(line, dict) and isinstance(line.get("id"), str):
        return line["id"]
    return ""


def _decode(line: str) -> Mark | None:
    try:
        # Every rule but the book's: a mark is kept though its book is gone.
        return _one(json.loads(line), lambda book_id: True)
    except (ValueError, TypeError):
        log.warning("mark store: skipping a line that does not decode")
        return None


def _newest_first(marks: Iterable[Mark]) -> list[Mark]:
    # A batch can carry marks older than the batch before it, so the order of
    # the lines is not the order the words were marked in. Of two marks at one
    # time, the one that arrived later comes first.
    order = sorted(enumerate(marks), key=lambda pair: (pair[1].at, pair[0]), reverse=True)
    return [mark for _, mark in order]


def _mark_line(mark: Mark) -> str:
    return json.dumps(
        {
            "id": mark.id,
            "at": mark.at.isoformat(),
            "source": mark.source,
            "scope": mark.scope,
            "mode": mark.mode,
            "gap": mark.gap,
            "round": mark.round,
            "of": mark.of,
            "hint": mark.hint,
            "text": mark.text,
            "ok": mark.ok,
        },
        ensure_ascii=False,
    )
