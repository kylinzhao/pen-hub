"""One voice turn: the recording in, the pen speaking the agent's answer out.

The pipeline sees only the ports from pen_hub.ports and the wire contract;
every failure becomes a spoken sentence instead of an exception, because the
person holding the pen has no other way to learn what happened. The caller
owns the history list and any admission policy (busy, routing); this module
only runs the turn.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
from collections.abc import Awaitable, Callable

from pen_hub.contracts import wand
from pen_hub.contracts.wand import HostMessage
from pen_hub.ports import Agent, ChatTurn, MemoStore, SpeechToText

log = logging.getLogger(__name__)

Sender = Callable[[HostMessage], Awaitable[None]]

THINKING_FOCUS = "正在思考"
NOT_HEARD_FOCUS = "没有听清"
BRAIN_DOWN_FOCUS = "大脑没有回应"
NOT_HEARD = "没有听清，请再说一遍。"
BRAIN_DOWN = "家里的大脑没有回应，请稍后再说。"
MEMO_SAVED_FOCUS = "已记下"
MEMO_FAILED_FOCUS = "没有记下"
MEMO_FAILED = "这条没有记下来，请稍后再说。"

MAX_HISTORY_MESSAGES = 40
SCREEN_HEAD_CHARS = 24

# Emoji and the marks that glue them into one picture, by code range, because
# the stdlib has no emoji property to ask. × ÷ ± ℃ and the arrows sit outside
# the ranges on purpose: an answer to a child may need them.
_EMOJI = re.compile(
    "[\u200d\u20e3\ufe00-\ufe0f\u2300-\u23ff\u2600-\u27bf\u2b00-\u2bff\U0001f000-\U0001faff]"
)

# What a model writes for an eye. The pen reads the reply aloud.
_CODE_FENCE = re.compile(r"```[\w+-]*(?:\n|$)")
_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_ADDRESS = re.compile(r"https?://[^\s，。！？；：、）」』】]*")
_RULE_OR_BULLET = re.compile(r"(?m)^[ \t]*(?:-{3,}[ \t]*$|[-+•](?=[ \t])|>+)")
_STRIKE = re.compile(r"~~")
_EMPHASIS = re.compile(r"[*_`#]+")
_MARKDOWN = (
    (_CODE_FENCE, ""),
    (_LINK, r"\1"),  # a link keeps its words
    (_ADDRESS, ""),
    (_RULE_OR_BULLET, ""),
    (_STRIKE, ""),
    (_EMPHASIS, ""),
)


def fit_answer(reply: str, max_chars: int) -> str:
    """Strip what a child cannot hear from an agent's reply, then keep at most
    `max_chars` of it, ending after a sentence ender when one falls inside."""
    text = _EMOJI.sub("", reply)
    for mark, replacement in _MARKDOWN:
        text = mark.sub(replacement, text)
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n+", "\n", text).strip()
    pieces = wand.split_for_speech(text, max_chars)
    return pieces[0].replace("\n", " ") if pieces else ""


async def run_voice_turn(
    send: Sender,
    *,
    asr: SpeechToText,
    agent: Agent,
    history: list[ChatTurn],
    wav: bytes,
    max_chars: int,
    budget_s: float,
) -> None:
    """Show the pen that work is running, then answer it in speakable pieces
    that together are at most `max_chars`. Hearing the question and the answer
    costs at most `budget_s`, whatever the recogniser and the agent do."""
    question: str | None = None
    await send(wand.State(status="running", focus=THINKING_FOCUS))
    try:
        async with asyncio.timeout(budget_s):
            question = (await asr.transcribe(wav)).strip()
            if not question:
                await send(wand.TtsSpeak(text=NOT_HEARD))
                await send(wand.State(status="idle", focus=NOT_HEARD_FOCUS))
                return
            pieces = [piece async for piece in agent.ask(history, question)]
            answer = fit_answer("".join(pieces), max_chars)
        if not answer:
            raise ValueError("the agent returned nothing to say")
        history.append(ChatTurn(role="user", content=question))
        history.append(ChatTurn(role="assistant", content=answer))
        del history[:-MAX_HISTORY_MESSAGES]
        for chunk in wand.split_for_speech(answer):
            await send(wand.TtsSpeak(text=chunk))
        await send(wand.State(status="idle", focus=answer[:SCREEN_HEAD_CHARS], last_text=question))
    except Exception:
        log.warning("voice turn failed", exc_info=True)
        await _try_send(send, wand.TtsSpeak(text=BRAIN_DOWN))
        await _try_send(send, wand.State(status="idle", focus=BRAIN_DOWN_FOCUS, last_text=question))


async def _try_send(send: Sender, message: HostMessage) -> None:
    with contextlib.suppress(ConnectionError):
        await send(message)


async def run_memo_turn(send: Sender, *, asr: SpeechToText, store: MemoStore, wav: bytes) -> None:
    """File what was said as a memo and speak a confirmation that repeats the words."""
    text: str | None = None
    await send(wand.State(status="running", focus=THINKING_FOCUS))
    try:
        text = (await asr.transcribe(wav)).strip()
        if not text:
            await send(wand.TtsSpeak(text=NOT_HEARD))
            await send(wand.State(status="idle", focus=NOT_HEARD_FOCUS))
            return
        memo = await store.add(text, source="pen")
        for chunk in wand.split_for_speech(f"记下了：{memo.text}"):
            await send(wand.TtsSpeak(text=chunk))
        await send(wand.State(status="idle", focus=MEMO_SAVED_FOCUS, last_text=text))
    except Exception:
        log.warning("memo turn failed", exc_info=True)
        await _try_send(send, wand.TtsSpeak(text=MEMO_FAILED))
        await _try_send(send, wand.State(status="idle", focus=MEMO_FAILED_FOCUS, last_text=text))
