"""The Agent port on a second brain, and the hub's agent with that brain behind Hermes.

`AnthropicAgent` speaks the Anthropic Messages format, which GLM serves as well
(`POST {base_url}/v1/messages`). `build_agent` is what the hub and the revival
gateway ask. It is Hermes alone, as before, unless `fallback_base_url` and
`fallback_api_key` are both set. Then a `FallbackAgent` holds the two. Hermes has
`fallback_after_s` of the wait and never more than the whole of it. When it errs,
hangs or says nothing, the fallback gets what is left of the wait.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Sequence
from typing import Any
from urllib.parse import urlsplit

import httpx

from pen_hub.config import Settings
from pen_hub.hermes import PROBE_TIMEOUT_S, HermesAgent, system_prompt_for
from pen_hub.ports import Agent, ChatTurn

log = logging.getLogger(__name__)

ANTHROPIC_VERSION = "2023-06-01"
# The most an answer may run to in the fallback's own tokens. Two or three
# sentences for a child take far fewer.
MAX_TOKENS = 512
# What an endpoint answers when the key is wrong. The GET of `healthy` is
# answered 404 or 405 instead when the key is taken.
KEY_REFUSED = frozenset({401, 403})
# httpx sends loopback through the macOS system proxy, where urllib (hermes.py)
# keeps it off (`proxy_bypass`). Measured on the dev Mac, which has one: a GET
# to a loopback port nobody listens on was answered by the proxy, 502 after
# 3.6 s, and the endpoint was never asked. A loopback address is local by
# definition, so no proxy is used for it.
_LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})


class AnthropicAgent:
    """One blocking POST in a worker thread; failures surface as exceptions."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        timeout_s: float,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._system_prompt = system_prompt
        self._timeout_s = timeout_s
        self._trust_env = urlsplit(self._base_url).hostname not in _LOOPBACK

    def ask(self, history: Sequence[ChatTurn], question: str) -> AsyncIterator[str]:
        return self._ask(list(history), question)

    async def healthy(self) -> bool:
        """One GET on the messages path, bounded. It costs no tokens, because
        nothing is generated on a GET: an endpoint that takes the key answers
        404 or 405. False when nothing answers in time, when the key is refused
        (401, 403), and on a 5xx. So it proves that the host is there and did
        not reject the key. Whether the model answers stays unasked."""
        try:
            status = await asyncio.wait_for(asyncio.to_thread(self._status), PROBE_TIMEOUT_S)
        except (OSError, httpx.HTTPError):
            return False
        return status < 500 and status not in KEY_REFUSED

    def _status(self) -> int:
        with httpx.Client(timeout=PROBE_TIMEOUT_S, trust_env=self._trust_env) as client:
            response = client.get(f"{self._base_url}/v1/messages", headers=self._headers())
        return response.status_code

    # The HTTP timeout bounds each read. The wait bounds the whole request, so
    # a server that trickles bytes gives up at the same moment (hermes.py).
    async def _ask(self, history: list[ChatTurn], question: str) -> AsyncIterator[str]:
        answer = await asyncio.wait_for(
            asyncio.to_thread(self._post, history, question), self._timeout_s
        )
        yield answer

    def _post(self, history: Sequence[ChatTurn], question: str) -> str:
        carried = [{"role": turn.role, "content": turn.content} for turn in history]
        body = {
            "model": self._model,
            "max_tokens": MAX_TOKENS,
            "system": self._system_prompt,
            "messages": [*carried, {"role": "user", "content": question}],
        }
        with httpx.Client(timeout=self._timeout_s, trust_env=self._trust_env) as client:
            response = client.post(
                f"{self._base_url}/v1/messages",
                headers=self._headers() | {"Content-Type": "application/json"},
                content=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            )
            response.raise_for_status()
        return _answer_text(response.json())

    def _headers(self) -> dict[str, str]:
        return {"x-api-key": self._api_key, "anthropic-version": ANTHROPIC_VERSION}


class FallbackAgent:
    """The primary brain, and the secondary when the primary errs, hangs or says
    nothing. When both fail, the secondary's exception goes on: the callers
    already turn it into the failure sentence (turns.run_voice_turn, revival).

    The primary's own timeout is `fallback_after_s` or the whole wait, whichever
    is shorter (build_agent). The secondary's is the whole wait, and each
    question is cut here at what is left of the wait when the primary gave up.
    One question therefore waits at most `budget_s`, with or without the fallback.
    A primary that used the whole wait leaves nothing to ask with, so the
    fallback is not asked and the primary's error goes on instead."""

    def __init__(self, *, primary: Agent, secondary: Agent, budget_s: float) -> None:
        self._primary = primary
        self._secondary = secondary
        self._budget_s = budget_s

    def ask(self, history: Sequence[ChatTurn], question: str) -> AsyncIterator[str]:
        return self._ask(list(history), question)

    async def healthy(self) -> bool:
        """The primary's verdict, and the secondary's only when the primary is down."""
        return await self._primary.healthy() or await self._secondary.healthy()

    async def _ask(self, history: list[ChatTurn], question: str) -> AsyncIterator[str]:
        deadline = time.monotonic() + self._budget_s
        try:
            # Held back until the primary is done, so that one which fails
            # halfway leaves nothing of itself in the answer.
            pieces = [piece async for piece in self._primary.ask(history, question)]
        except Exception as error:
            failure: Exception = error
            log.warning("the primary brain did not answer: %r", error)
        else:
            if any(piece.strip() for piece in pieces):
                for piece in pieces:
                    yield piece
                return
            failure = TimeoutError("the primary brain had nothing to say")
            log.warning("the primary brain had nothing to say; asking the fallback")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise failure
        async with asyncio.timeout(remaining):
            async for piece in self._secondary.ask(history, question):
                yield piece


def build_agent(
    settings: Settings,
    *,
    system_prompt: str | None = None,
    timeout_s: float | None = None,
    session_id: str | None = None,
) -> Agent:
    """The agent the hub and the gateway ask. An argument left out is what the
    chat uses (HermesAgent.from_settings). Without `fallback_base_url` and
    `fallback_api_key` both set, this is Hermes alone, with the whole wait."""
    budget_s = settings.turn_budget_s if timeout_s is None else timeout_s
    prompt = system_prompt_for(settings) if system_prompt is None else system_prompt
    base_url = settings.fallback_base_url.strip()
    api_key = settings.fallback_api_key.strip()
    if not (base_url and api_key):
        return HermesAgent.from_settings(
            settings, system_prompt=prompt, timeout_s=budget_s, session_id=session_id
        )
    return FallbackAgent(
        primary=HermesAgent.from_settings(
            settings,
            system_prompt=prompt,
            timeout_s=min(settings.fallback_after_s, budget_s),
            session_id=session_id,
        ),
        secondary=AnthropicAgent(
            base_url=base_url,
            api_key=api_key,
            model=settings.fallback_model,
            system_prompt=prompt,
            timeout_s=budget_s,
        ),
        budget_s=budget_s,
    )


def _answer_text(payload: Any) -> str:
    """The words of a Messages answer: its text blocks joined. A thinking block is
    left out, and an answer without a content list is not an answer."""
    blocks = payload.get("content") if isinstance(payload, dict) else None
    if not isinstance(blocks, list):
        raise ValueError("the fallback answer has no content list")
    said = []
    for block in blocks:
        if isinstance(block, dict) and block.get("type") == "text":
            text = block.get("text")
            if not isinstance(text, str):
                raise ValueError("a fallback text block has no string text")
            said.append(text)
    return "".join(said)
