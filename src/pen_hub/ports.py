"""What the hub core needs from the outside. It depends on these names and nothing else."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class SpeechToText(Protocol):
    async def transcribe(self, wav: bytes) -> str: ...


class PhotoToText(Protocol):
    """Reads the printed text in one frame of the pen's camera, as it was printed.
    Empty when there is none to read."""

    async def read(self, frame: bytes) -> str: ...


@dataclass(frozen=True, kw_only=True, slots=True)
class ChatTurn:
    role: str  # "user" or "assistant"
    content: str


class Agent(Protocol):
    """Yields the answer as text pieces, largest first when the backend cannot stream.

    `healthy` is bounded in time, and is False when the backend refuses, errors or hangs.
    """

    def ask(self, history: Sequence[ChatTurn], question: str) -> AsyncIterator[str]: ...

    async def healthy(self) -> bool: ...


@dataclass(frozen=True, kw_only=True, slots=True)
class Memo:
    id: str
    text: str
    source: str
    created_at: datetime


class MemoStore(Protocol):
    async def add(self, text: str, *, source: str) -> Memo: ...

    async def recent(self, limit: int = 20) -> Sequence[Memo]: ...
