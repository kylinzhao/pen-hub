"""The Agent port pointed at a Hermes API server (OpenAI chat-completions format).

Every Hermes request is a full agent run, so the port's timeout defaults to
60 s (settings.hermes_timeout_s). The call is deliberately non-streaming for
now: one POST, the whole answer as a single piece. Brief section 8 (E1)
reserves the streaming decision for measured numbers, and the port already
returns pieces, so a streaming adapter can replace this class without the
hub core noticing. `healthy()` is this adapter's bounded /health probe for
the hub's `/healthz`; the frozen Agent port carries no health method.
"""

from __future__ import annotations

import asyncio
import json
import logging
import urllib.request
from collections.abc import AsyncIterator, Sequence
from http.client import HTTPException
from typing import Any

from pen_hub.config import Settings
from pen_hub.ports import ChatTurn

log = logging.getLogger(__name__)

# Belt over the socket timeout: to_thread results are also awaited behind a
# wait_for, so a pathological server cannot wedge a turn past the deadline.
TIMEOUT_MARGIN_S = 5.0

# A /health answer on the LAN takes milliseconds; 3 s covers a loaded server
# many times over without holding /healthz near a full agent-run timeout.
PROBE_TIMEOUT_S = 3.0


class HermesAgent:
    """Blocking HTTP in a worker thread; failures surface as exceptions."""

    def __init__(self, *, base_url: str, api_key: str, model: str, timeout_s: float) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout_s = timeout_s

    @classmethod
    def from_settings(cls, settings: Settings) -> HermesAgent:
        return cls(
            base_url=settings.hermes_base_url,
            api_key=settings.hermes_api_key,
            model=settings.hermes_model,
            timeout_s=settings.hermes_timeout_s,
        )

    def ask(self, history: Sequence[ChatTurn], question: str) -> AsyncIterator[str]:
        return self._ask(list(history), question)

    async def healthy(self) -> bool:
        """One GET on /health, bounded: False when Hermes refuses, errs or hangs
        past the probe bound. Bounded here rather than at settings.hermes_timeout_s
        because a hung brain must not hold /healthz for a full agent run."""
        try:
            await asyncio.wait_for(asyncio.to_thread(self._probe), PROBE_TIMEOUT_S)
        except (OSError, HTTPException):
            return False
        return True

    def _probe(self) -> None:
        # /health lives at the server root, while the API base carries /v1.
        request = urllib.request.Request(
            f"{self._base_url.removesuffix('/v1')}/health",
            headers={"Authorization": f"Bearer {self._api_key}"},
        )
        with urllib.request.urlopen(request, timeout=PROBE_TIMEOUT_S) as response:
            response.read()

    async def _ask(self, history: list[ChatTurn], question: str) -> AsyncIterator[str]:
        answer = await asyncio.wait_for(
            asyncio.to_thread(self._post, history, question), self._timeout_s + TIMEOUT_MARGIN_S
        )
        yield answer

    def _post(self, history: Sequence[ChatTurn], question: str) -> str:
        body = {
            "model": self._model,
            "messages": self._messages(history, question),
        }
        request = urllib.request.Request(
            f"{self._base_url}/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
            payload = json.loads(response.read())
        return _answer_text(payload)

    def _messages(self, history: Sequence[ChatTurn], question: str) -> list[dict[str, str]]:
        carried = [{"role": turn.role, "content": turn.content} for turn in history]
        return carried + [{"role": "user", "content": question}]


def _answer_text(payload: Any) -> str:
    content = payload["choices"][0]["message"]["content"]
    if not isinstance(content, str):
        raise ValueError("hermes answer content is not a string")
    return content
