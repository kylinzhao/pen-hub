"""Word books the parent imports, the draft an import is checked in, and how a
box of lines is parsed (docs/research/dictation.md sections 3 and 4.2).

A word book is a named list of English words with the Chinese the pen reads in
a Chinese round. On the backend's 词书 page the parent pastes a box of lines;
the hub parses them, asks GLM for the meaning of a word brought without one,
and the parent checks and changes every meaning on one page before the book is
written. What is kept between those pages is a draft on the hub, in memory and
bound to the parent's session: the words never travel back through the
browser, only the draft's id and the meanings on the page.

File shape: one JSON object per line, oldest line first, each one change —
`{"op": "put", "at": ..., "book": {"id", "name", "updated", "entries":
[{"text", "hint"}]}}` or `{"op": "delete", "id": ..., "at": ...}`. The latest
line for an id wins, so a book is changed by writing it again and removed by
a delete line.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pen_hub.ports import Agent

log = logging.getLogger(__name__)

# Section 3: what one book may hold. Forty letters and thirty characters are
# what the pen's marking page sets in two lines (design 6.2). Two hundred
# words is the pen's longest round (dict_once.sh, ROUND_MAX): a book is
# dictated whole, so it cannot be longer than that.
MAX_ENTRIES = 200
MAX_TEXT_CHARS = 40
MAX_HINT_CHARS = 30
MAX_NAME_CHARS = 40
# The box the parent pastes into (section 4.2).
MAX_BODY_BYTES = 64 * 1024

# The brain is asked 25 words at a time, each batch within 12 seconds, and at
# most 50 words in the 30 seconds one click may take (section 4.2). Two batches
# of 12 seconds leave 6 of the 30 for the rest of the click.
MEANING_BATCH = 25
MEANINGS_A_CLICK = 50
BATCH_S = 12.0
CLICK_S = 30.0
# A meaning from the brain is cut here (section 4.2): a gloss for a grade-4
# child, one the pen's marking page holds in two lines.
MEANING_CHARS = 12

MEANINGS_PROMPT = (
    "你给小学生听写用的英语单词表补中文释义。每次给你一个带编号的英文单词表，"
    "每个单词写出它最常用的一个中文意思，不超过 12 个字。"
    "严格按“编号<TAB>释义”的格式一行一个地回答，编号和单词表一致。"
    "不要词性，不要音标，不要例句，不要解释，不要 Markdown。"
)

# Why a line of a box is left out.
NOT_UNDERSTOOD = "not_understood"
NO_LETTERS = "no_letters"
TOO_LONG = "too_long"
TOO_MANY = "too_many"


@dataclass(frozen=True, kw_only=True, slots=True)
class Entry:
    """One word of a book and its Chinese. The Chinese may be empty: the pen
    then reads the English and looks the word up in the factory dictionary."""

    text: str
    hint: str


@dataclass(frozen=True, kw_only=True, slots=True)
class WordBook:
    """A word book as the pen dictates it, whole and in this order."""

    id: str
    name: str
    updated: datetime
    entries: tuple[Entry, ...]


@dataclass(frozen=True, kw_only=True, slots=True)
class Problem:
    """A line of the box that is not in the draft, and why."""

    line: int
    text: str
    reason: str


@dataclass(frozen=True, kw_only=True, slots=True)
class Folded:
    """A line whose word was already in the draft: the first one stays."""

    line: int
    text: str


@dataclass(frozen=True, kw_only=True, slots=True)
class Parsed:
    """A box of lines after `parse_lines`: the pairs it gave, the lines left
    out, and the lines folded into a word before them."""

    entries: list[Entry]
    problems: list[Problem]
    duplicates: list[Folded]


_ID = re.compile(r"wb-[0-9a-f]{12}")


def new_book_id() -> str:
    """A word book's id: `wb-` and 12 hexadecimal characters, made with `secrets`."""
    return f"wb-{secrets.token_hex(6)}"


def is_book_id(value: str) -> bool:
    """Whether `value` is shaped like a word book's id. Only the shape: whether
    the hub has that book is another question."""
    return _ID.fullmatch(value) is not None


# The English part of a line, from its first character: words of letters with
# apostrophes and hyphens, one space apart. It stops at anything else, so a
# Chinese character, a digit or a second space ends it.
_ENGLISH = re.compile(r"[A-Za-z'-]+(?: [A-Za-z'-]+)*")
# Between the English and the Chinese: blanks, one of the separators a word
# list is written with, blanks again, and then a Chinese character.
_HAN = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002ebef"
_GAP = re.compile(rf"\s*(?:[|｜,，:：]\s*)?(?=[{_HAN}])")
# A tab right after the English is the hub's own way of writing a pair, the one
# 返回修改 writes the box back in: everything after it is the meaning, whatever
# it starts with, so a meaning such as "n. 苹果" survives the trip back.
_TAB = re.compile(r"\s*\t(.*)", re.DOTALL)
# A line of the brain's answer: a number, then a tab or blanks (a `.` or `、`
# after the number is forgiven), then the meaning. Six digits is more than any
# row, and keeps a longer run of them from being read as a number.
_NUMBERED = re.compile(r"(\d{1,6})(?:[.、．]\s*|\s+)(.*)")
_SHOWN_LINE_CHARS = 60


def parse_lines(text: str) -> Parsed:
    """The pairs in the box (section 4.2, step 1). A line is a word, then its
    Chinese or nothing. A word twice, folded by `casefold`, is kept once. A
    line that cannot be read, a word too long or without a letter, and every
    word past the two thousandth, is a problem and is left out."""
    entries: list[Entry] = []
    problems: list[Problem] = []
    duplicates: list[Folded] = []
    seen: set[str] = set()
    # A box may open with a byte-order mark, which is not part of a word.
    for number, raw in enumerate(text.lstrip("\ufeff").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        read = _read(line)
        if isinstance(read, str):
            problems.append(Problem(line=number, text=line[:_SHOWN_LINE_CHARS], reason=read))
            continue
        folded = read.text.casefold()
        if folded in seen:
            duplicates.append(Folded(line=number, text=read.text))
        elif len(entries) == MAX_ENTRIES:
            problems.append(Problem(line=number, text=line[:_SHOWN_LINE_CHARS], reason=TOO_MANY))
        else:
            seen.add(folded)
            entries.append(read)
    return Parsed(entries=entries, problems=problems, duplicates=duplicates)


def _read(line: str) -> Entry | str:
    """One line as a pair, or the reason it cannot be one."""
    # A curly apostrophe reads as the straight one, so a word copied out of a
    # document is still a word.
    line = line.replace("’", "'").replace("‘", "'")
    word = _ENGLISH.match(line)
    if word is None:
        return NOT_UNDERSTOOD
    text = word.group()
    if not any(character.isalpha() for character in text):
        return NO_LETTERS
    if len(text) > MAX_TEXT_CHARS:
        return TOO_LONG
    rest = line[word.end() :]
    if not rest:
        return Entry(text=text, hint="")
    tab = _TAB.match(rest)
    if tab is not None:
        hint = tab.group(1)
    else:
        gap = _GAP.match(rest)
        if gap is None:
            return NOT_UNDERSTOOD
        hint = rest[gap.end() :]
    # A meaning is cut, not refused: the word is the parent's, and the check
    # page is where a meaning is put right.
    return Entry(text=text, hint=tidy(hint, MAX_HINT_CHARS))


def tidy(value: str, limit: int) -> str:
    """A meaning as a draft or a book keeps it: trimmed, its blanks single, and
    at most `limit` characters. What comes off is what the parent did not mean
    to write, or what the page has no room for."""
    return " ".join(value.split())[:limit]


def check(name: str, entries: Sequence[Entry]) -> str:
    """Why `name` and `entries` cannot be a word book, or "" when they can. It is
    what the store holds every book to, asked once more before a draft is saved."""
    name = name.strip()
    if not name:
        return "请填词书的名字。"
    if len(name) > MAX_NAME_CHARS:
        return f"词书名太长了，最多 {MAX_NAME_CHARS} 个字。"
    if not entries:
        return "词书里一个词也没有。"
    if len(entries) > MAX_ENTRIES:
        return f"词太多了，最多 {MAX_ENTRIES} 个词。"
    for entry in entries:
        if len(entry.text) > MAX_TEXT_CHARS or not any(c.isalpha() for c in entry.text):
            return f"「{entry.text[:MAX_TEXT_CHARS]}」不是一个能听写的词。"
        if len(entry.hint) > MAX_HINT_CHARS:
            return f"「{entry.text}」的释义太长了，最多 {MAX_HINT_CHARS} 个字。"
    return ""


def box_text(entries: Sequence[Entry]) -> str:
    """The lines a draft goes back into the box as: a word and its meaning, a tab
    between them, which `_read` takes whole whatever the meaning starts with."""
    return "\n".join(
        f"{entry.text}\t{entry.hint}" if entry.hint else entry.text for entry in entries
    )


def meanings_of(answer: str, count: int) -> dict[int, str]:
    """The lines of a brain's answer as the place of a word (from 0, of `count`
    asked) and its meaning. A line that is not `n<TAB>meaning`, a number that is
    not one of the rows, an empty meaning or a second meaning for a row is
    dropped: a meaning must land on its own row or nowhere."""
    found: dict[int, str] = {}
    for raw in answer.splitlines():
        read = _NUMBERED.fullmatch(raw.strip())
        if read is None:
            continue
        number = int(read.group(1))
        meaning = tidy(read.group(2).strip("*`"), MEANING_CHARS)
        if 1 <= number <= count and meaning and number - 1 not in found:
            found[number - 1] = meaning
    return found


@dataclass(frozen=True, kw_only=True, slots=True)
class Meanings:
    """What one asking got: a meaning by the place of its word among those
    asked, how many words were in batches that were answered, and how many were
    not (the brain failed, or the click ran out of time)."""

    found: dict[int, str]
    answered: int
    silent: int


@dataclass(frozen=True, kw_only=True, slots=True)
class Topped:
    """What one click of 「再补 50 个释义」 came to, for the page to say."""

    # False when no fallback is configured: then nobody was asked.
    configured: bool
    asked: int
    found: int
    silent: int


async def ask_meanings(
    agent: Agent, words: Sequence[str], *, batch_s: float = BATCH_S, click_s: float = CLICK_S
) -> Meanings:
    """Ask the brain for the meaning of each of `words`, 25 at a time, each batch
    within `batch_s` and the whole list within `click_s`. A batch the brain does
    not answer ends the asking: what is left is counted in `silent` and stays
    for the next click or for the parent."""
    found: dict[int, str] = {}
    answered = 0
    try:
        async with asyncio.timeout(click_s):
            for start in range(0, len(words), MEANING_BATCH):
                batch = words[start : start + MEANING_BATCH]
                try:
                    async with asyncio.timeout(batch_s):
                        answer = "".join([piece async for piece in agent.ask([], _numbered(batch))])
                except Exception:
                    log.warning(
                        "the brain gave no meanings for a batch of %d words",
                        len(batch),
                        exc_info=True,
                    )
                    break
                found.update(
                    {start + n: hint for n, hint in meanings_of(answer, len(batch)).items()}
                )
                answered = start + len(batch)
    except TimeoutError:
        log.warning("the meanings ran past the %s seconds a click may take", click_s)
    return Meanings(found=found, answered=answered, silent=len(words) - answered)


def _numbered(words: Sequence[str]) -> str:
    return "\n".join(f"{number}\t{word}" for number, word in enumerate(words, start=1))


@dataclass(slots=True)
class Draft:
    """One import between its check page and its book: what the box parsed into,
    with the meaning each word has so far. `asked` is how far the brain has been
    asked: a word before it is never asked again, so one the brain left empty
    stays empty, and so does one the parent cleared on purpose."""

    id: str
    session: str
    name: str
    entries: list[Entry]
    problems: list[Problem]
    duplicates: list[Folded]
    asked: int = 0
    # The rows being asked of the brain right now, so that a second 再补 while
    # one waits asks for others; and the rows whose meaning the parent cleared
    # on purpose, which are never asked.
    reserved: set[int] = field(default_factory=set)
    cleared: set[int] = field(default_factory=set)
    seen: float = 0.0

    @property
    def missing(self) -> int:
        return sum(1 for entry in self.entries if not entry.hint)


async def top_up(
    draft: Draft, agent: Agent | None, *, batch_s: float = BATCH_S, click_s: float = CLICK_S
) -> Topped:
    """Fill what a draft still lacks: the meanings of its next fifty empty words
    from where the last asking stopped. With no brain (`agent` None) the draft
    stays as it is."""
    if agent is None:
        return Topped(configured=False, asked=0, found=0, silent=0)
    wanted = [
        number
        for number, entry in enumerate(draft.entries)
        if number >= draft.asked
        and not entry.hint
        and number not in draft.cleared
        and number not in draft.reserved
    ][:MEANINGS_A_CLICK]
    # The rows are reserved before the brain is asked, so that a second 再补
    # while this one waits asks for the next ones and not for these again.
    draft.reserved.update(wanted)
    try:
        got = await ask_meanings(
            agent,
            [draft.entries[number].text for number in wanted],
            batch_s=batch_s,
            click_s=click_s,
        )
    finally:
        draft.reserved.difference_update(wanted)
    for at, hint in got.found.items():
        number = wanted[at]
        # Only a row that is still empty: what the parent typed meanwhile stays.
        if not draft.entries[number].hint:
            draft.entries[number] = Entry(text=draft.entries[number].text, hint=hint)
    if got.answered:
        # How far the brain answered is how far is never asked again; what it did
        # not reach can be asked for by the next 再补.
        draft.asked = max(draft.asked, wanted[got.answered - 1] + 1)
    return Topped(configured=True, asked=len(wanted), found=len(got.found), silent=got.silent)


class Drafts:
    """The drafts of this run, in memory (section 4.2). A draft belongs to the
    session that opened it, is kept thirty minutes from its last use, and a
    session keeps at most five. All are gone with the run."""

    KEEP_S = 30 * 60
    A_SESSION = 5

    def __init__(self) -> None:
        self._drafts: dict[str, Draft] = {}
        self._saved: dict[str, tuple[str, float]] = {}

    def open(self, session: str, name: str, parsed: Parsed, *, now: float) -> Draft:
        """A draft for what the box parsed into. The oldest of the session's goes
        when it already has five."""
        self._sweep(now)
        mine = [draft for draft in self._drafts.values() if draft.session == session]
        for stale in mine[: max(0, len(mine) - self.A_SESSION + 1)]:
            del self._drafts[stale.id]
        draft = Draft(
            id=secrets.token_hex(16),
            session=session,
            name=name,
            entries=list(parsed.entries),
            problems=list(parsed.problems),
            duplicates=list(parsed.duplicates),
            seen=now,
        )
        self._drafts[draft.id] = draft
        return draft

    def get(self, session: str, draft_id: str, *, now: float) -> Draft | None:
        """The draft `draft_id` of `session`. None when it is another session's,
        when it was saved, or when thirty minutes passed since it was last used;
        the caller is told none of these apart, since the answer is the same:
        paste the box again."""
        self._sweep(now)
        draft = self._drafts.get(draft_id)
        if draft is None or draft.session != session:
            return None
        if now - draft.seen >= self.KEEP_S:
            del self._drafts[draft_id]
            return None
        draft.seen = now
        return draft

    def forget(self, draft_id: str, *, now: float) -> None:
        """The draft became a book. It is remembered as saved for as long as it
        would have been kept, so a second POST of it is told the book was saved
        and makes no second one."""
        draft = self._drafts.pop(draft_id, None)
        if draft is not None:
            self._saved[draft_id] = (draft.session, now)

    def was_saved(self, session: str, draft_id: str, *, now: float) -> bool:
        """Whether `draft_id` named a draft of `session` that became a book."""
        self._sweep(now)
        saved = self._saved.get(draft_id)
        return saved is not None and saved[0] == session and now - saved[1] < self.KEEP_S

    def _sweep(self, now: float) -> None:
        for draft_id, draft in list(self._drafts.items()):
            if now - draft.seen >= self.KEEP_S:
                del self._drafts[draft_id]
        for draft_id, (_, saved_at) in list(self._saved.items()):
            if now - saved_at >= self.KEEP_S:
                del self._saved[draft_id]


class JsonlWordBookStore:
    """Appends every change of a word book as one line; the latest line for an
    id is the book."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._books: dict[str, WordBook] = {}
        self._loaded = False

    async def load(self) -> None:
        """Read the lines already on disk. Safe to call more than once."""
        self._ensure_loaded()

    async def list(self, q: str = "") -> Sequence[WordBook]:
        """Every book, newest first, whose name has `q`."""
        self._ensure_loaded()
        needle = q.casefold()
        return [
            book
            for book in _newest_first(self._books.values())
            if not needle or needle in book.name.casefold()
        ]

    async def get(self, book_id: str) -> WordBook | None:
        self._ensure_loaded()
        return self._books.get(book_id)

    async def put(self, book: WordBook) -> None:
        """Append `book` as it is. A book that breaks the limits of section 3
        is refused with ValueError, so the file never holds one."""
        self._ensure_loaded()
        if problem := check(book.name, book.entries):
            raise ValueError(problem)
        self._append({"op": "put", "at": _now(), "book": _book_json(book)})
        # Indexed only once the file has it, as the other stores are: a write
        # that fails must not leave the hub remembering a book it never kept.
        self._books[book.id] = book

    async def delete(self, book_id: str) -> bool:
        """Remove a book with a delete line. False when there was no such book."""
        self._ensure_loaded()
        if book_id not in self._books:
            return False
        self._append({"op": "delete", "id": book_id, "at": _now()})
        del self._books[book_id]
        return True

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        try:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return
        except OSError:
            log.warning("word book store: cannot read %s", self._path, exc_info=True)
            return
        for line in lines:
            try:
                raw = json.loads(line)
            except ValueError:
                raw = None
            book = _decode(raw)
            if book is not None:
                self._books[book.id] = book
            elif (
                isinstance(raw, dict)
                and raw.get("op") == "delete"
                and isinstance(raw.get("id"), str)
            ):
                self._books.pop(raw["id"], None)
            else:
                log.warning("word book store: skipping a line that does not decode")

    def _append(self, change: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(change, ensure_ascii=False) + "\n")


def _decode(raw: object) -> WordBook | None:
    """The book of a put line, or None when the line is not one or the book is
    not one the hub would have written."""
    if not isinstance(raw, dict) or raw.get("op") != "put":
        return None
    body = raw.get("book")
    try:
        if not isinstance(body, dict):
            raise TypeError
        identity, name, items = body["id"], body["name"], body["entries"]
        if (
            not isinstance(identity, str)
            or not isinstance(name, str)
            or not isinstance(items, list)
        ):
            raise TypeError
        if not all(_is_entry(item) for item in items):
            raise TypeError
        book = WordBook(
            id=identity,
            name=name,
            updated=datetime.fromisoformat(body["updated"]),
            entries=tuple(Entry(text=item["text"], hint=item.get("hint", "")) for item in items),
        )
    except (ValueError, KeyError, TypeError):
        return None
    return None if check(book.name, book.entries) else book


def _is_entry(item: object) -> bool:
    return (
        isinstance(item, dict)
        and isinstance(item.get("text"), str)
        and isinstance(item.get("hint", ""), str)
    )


def _newest_first(books: Sequence[WordBook]) -> list[WordBook]:
    # Of two books updated at the same moment, the one that arrived later comes
    # first, as `_newest_first` in records.py has it.
    order = sorted(enumerate(books), key=lambda pair: (pair[1].updated, pair[0]), reverse=True)
    return [book for _, book in order]


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _book_json(book: WordBook) -> dict[str, object]:
    return {
        "id": book.id,
        "name": book.name,
        "updated": book.updated.isoformat(),
        "entries": [{"text": entry.text, "hint": entry.hint} for entry in book.entries],
    }
