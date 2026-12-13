"""What the hub says to the pen's function list.

The list is a QML file on the pen. It reaches the hub through one channel:
it asks the pen daemon for `switch_conversation {id, title}`, and the daemon
forwards that to the host verbatim (main.rs:1698-1711). The id names what
the screen wants:

- `launcher:<list>` or `launcher:<list>:<page>` put one page of that list on
  the screen, the first page when none is named;
- `read:<id>`, `word:<id>`, `history:<id>` have the pen read that entry;
- `launcher:capture` has the pen read the line its camera is on (pen_hub.capture).

The hub shapes the screen only through `state`. Its `conversations` array
reaches the QML with every string stripped of the glyphs the pen's font lacks
(main.rs:1140-1142, 219-248), so nothing here leans on one.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from pen_hub.contracts import wand
from pen_hub.readaloud import JsonlReadAloudStore
from pen_hub.records import JsonlLookupStore

# The screen is 320×170 (wand-protocol §11): four rows fit, two short lines each.
PAGE_SIZE = 4
TITLE_CHARS = 16
SUB_CHARS = 28

READING_FOCUS = "正在朗读"
NOTHING_YET = "还没有记录"

# The capture page's own words (pen-ui/Main.qml): what to call it, what it
# shows while the hub waits for the photo, and after it read the line or did not.
CAPTURE_TITLE = "识图朗读"
LOOKING_FOCUS = "正在看，请拿稳"
READ_FOCUS = "我读到的是"
UNREAD_FOCUS = "没有看清，再拍一次"

_PAGE_NUMBER = re.compile(r"[1-9][0-9]*")
_CUT_MARKS = "，。、；：,!?:; "


@dataclass(frozen=True, kw_only=True, slots=True)
class ShowPage:
    """`launcher:<list>[:<page>]`: put that page of the list on the screen."""

    list: str
    number: int


@dataclass(frozen=True, kw_only=True, slots=True)
class ReadEntry:
    """`<row>:<id>`: have the pen read that entry of the list."""

    list: str
    id: str


@dataclass(frozen=True, kw_only=True, slots=True)
class TakePhoto:
    """`launcher:capture`: have the pen read the line its camera is on."""


Intent = ShowPage | ReadEntry | TakePhoto


@dataclass(frozen=True, kw_only=True, slots=True)
class _Entry:
    """One row of a list, and what the pen says when the row is picked."""

    id: str
    title: str
    sub: str
    spoken: str


@dataclass(frozen=True, kw_only=True, slots=True)
class _List:
    """A list the screen can show: what to call it, and how its rows are made."""

    title: str
    hint: str
    # What every row's id starts with, so `word:w9` is the word whose newest lookup is w9.
    row_prefix: str
    entries: Callable[[JsonlReadAloudStore, JsonlLookupStore], Awaitable[Sequence[_Entry]]]


async def _read_entries(
    readalouds: JsonlReadAloudStore, lookups: JsonlLookupStore
) -> Sequence[_Entry]:
    """A pushed text is shown by its opening words, then by what follows them."""
    rows: list[_Entry] = []
    for pushed in await readalouds.recent():
        title, rest = _head(_one_line(pushed.text), TITLE_CHARS)
        rows.append(
            _Entry(id=pushed.id, title=title, sub=_head(rest, SUB_CHARS)[0], spoken=pushed.text)
        )
    return rows


async def _word_entries(
    readalouds: JsonlReadAloudStore, lookups: JsonlLookupStore
) -> Sequence[_Entry]:
    # The word book is read for its meaning. A word with none is read as the word.
    return [
        _Entry(id=word.id, title=word.text, sub=word.detail, spoken=word.detail or word.text)
        for word in await lookups.words()
    ]


async def _history_entries(
    readalouds: JsonlReadAloudStore, lookups: JsonlLookupStore
) -> Sequence[_Entry]:
    # History is read as what was scanned, a word or a sentence.
    return [
        _Entry(id=lookup.id, title=lookup.text, sub=lookup.detail, spoken=lookup.text)
        for lookup in await lookups.history()
    ]


LISTS: dict[str, _List] = {
    "read": _List(
        title="朗读", hint="点一条，笔读给你听", row_prefix="read", entries=_read_entries
    ),
    "words": _List(
        title="生词本", hint="点一个词，读它的意思", row_prefix="word", entries=_word_entries
    ),
    "history": _List(
        title="历史记录",
        hint="点一条，读你扫过的字",
        row_prefix="history",
        entries=_history_entries,
    ),
}
_LIST_OF_ROW_PREFIX = {which.row_prefix: name for name, which in LISTS.items()}


def intent_of(switch_id: str) -> Intent | None:
    """What the screen asked for. None when the id names nothing, and the hub lets it pass.

    An entry's id is everything after the row's first colon. A lookup's own id
    holds colons, as in `history:12:2026-12-13 22:17:11`, so a word book row
    goes back to the hub as `word:history:12:2026-12-13 22:17:11`."""
    parts = switch_id.split(":")
    if parts == ["launcher", "capture"]:
        return TakePhoto()
    if parts[0] == "launcher" and len(parts) in (2, 3) and parts[1] in LISTS:
        page = parts[2] if len(parts) == 3 else "1"
        if _PAGE_NUMBER.fullmatch(page):
            return ShowPage(list=parts[1], number=int(page))
    row, _, identity = switch_id.partition(":")
    if row in _LIST_OF_ROW_PREFIX and identity:
        return ReadEntry(list=_LIST_OF_ROW_PREFIX[row], id=identity)
    return None


async def page_state(
    page: ShowPage, *, readalouds: JsonlReadAloudStore, lookups: JsonlLookupStore
) -> wand.State:
    """The state that puts one page of a list on the screen. A page past the last shows the last."""
    which = LISTS[page.list]
    rows = [_row(which.row_prefix, entry) for entry in await which.entries(readalouds, lookups)]
    pages = max(1, -(-len(rows) // PAGE_SIZE))
    number = min(page.number, pages)
    return wand.State(
        conversation_title=which.title,
        focus=which.hint,
        conversations=rows[PAGE_SIZE * (number - 1) : PAGE_SIZE * number],
        last_text=f"第 {number}/{pages} 页" if rows else NOTHING_YET,
    )


async def entry_text(
    entry: ReadEntry, *, readalouds: JsonlReadAloudStore, lookups: JsonlLookupStore
) -> str | None:
    """What the pen reads for one entry. None when the list has no entry with that id."""
    entries = await LISTS[entry.list].entries(readalouds, lookups)
    return next((item.spoken for item in entries if item.id == entry.id), None)


def shown(text: str) -> str:
    """A text cut to the length of the screen's second line."""
    return _head(_one_line(text), SUB_CHARS)[0]


def _row(prefix: str, entry: _Entry) -> dict[str, str]:
    return {
        "id": f"{prefix}:{entry.id}",
        "title": _head(_one_line(entry.title), TITLE_CHARS)[0],
        "sub": _head(_one_line(entry.sub), SUB_CHARS)[0],
    }


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _head(line: str, keep: int) -> tuple[str, str]:
    """The first `keep` characters of a line, and what follows them."""
    if len(line) <= keep:
        return line, ""
    cut = keep - 3
    # A language written with spaces reads better cut after a word than in one.
    word_end = line.rfind(" ", cut // 2, cut)
    if word_end >= 0:
        cut = word_end
    # A mark of punctuation that the cut lands next to is left out on both sides.
    return line[:cut].rstrip(_CUT_MARKS) + "...", line[cut:].lstrip(_CUT_MARKS)
