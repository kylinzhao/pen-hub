"""The Agent port pointed at a Hermes API server (OpenAI chat-completions format).

Every Hermes request is a full agent run. A turn is bounded by
settings.turn_budget_s in run_voice_turn, and this adapter never waits past
that number. settings.hermes_timeout_s can only shorten the wait. The call is
non-streaming: one POST, the whole answer as a single piece, because streaming
brought its first words only about 1.5 s earlier (docs/research/
hermes-and-home-assistant.md). The port returns pieces, so a streaming adapter
can replace this class without the hub core noticing.

A chat request carries `X-Hermes-Session-Id` when settings.hermes_session_id is
set. The earlier turns still travel with each question, as before.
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

PROBE_TIMEOUT_S = 3.0


def system_prompt_for(settings: Settings) -> str:
    """The system message of every chat request: answer_prompt with the cap's
    number where it says {max_chars}, so the words and the cut agree."""
    return settings.answer_prompt.replace("{max_chars}", str(settings.answer_max_chars))


class HermesAgent:
    """Blocking HTTP in a worker thread; failures surface as exceptions."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        timeout_s: float,
        session_id: str,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._system_prompt = system_prompt
        self._timeout_s = timeout_s
        self._session_id = session_id

    @classmethod
    def from_settings(cls, settings: Settings) -> HermesAgent:
        # A request never waits past turn_budget_s. hermes_timeout_s still counts
        # below it because tests/e2e/conftest.py sets it to 3.0, and
        # test_a_hanging_hermes_is_given_up_on relies on that. The min goes once
        # the rig sets turn_budget_s instead.
        return cls(
            base_url=settings.hermes_base_url,
            api_key=settings.hermes_api_key,
            model=settings.hermes_model,
            system_prompt=system_prompt_for(settings),
            timeout_s=min(settings.hermes_timeout_s, settings.turn_budget_s),
            session_id=settings.hermes_session_id.strip(),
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

    # The socket timeout bounds each read. The wait bounds the whole request,
    # so a server that trickles bytes gives up at the same moment.
    async def _ask(self, history: list[ChatTurn], question: str) -> AsyncIterator[str]:
        answer = await asyncio.wait_for(
            asyncio.to_thread(self._post, history, question), self._timeout_s
        )
        yield answer

    def _post(self, history: Sequence[ChatTurn], question: str) -> str:
        body = {
            "model": self._model,
            "messages": self._messages(history, question),
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }
        if self._session_id:
            headers["X-Hermes-Session-Id"] = self._session_id
        request = urllib.request.Request(
            f"{self._base_url}/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
            payload = json.loads(response.read())
        return _answer_text(payload)

    def _messages(self, history: Sequence[ChatTurn], question: str) -> list[dict[str, str]]:
        carried = [{"role": turn.role, "content": turn.content} for turn in history]
        opening = {"role": "system", "content": self._system_prompt}
        return [opening, *carried, {"role": "user", "content": question}]


def _answer_text(payload: Any) -> str:
    content = payload["choices"][0]["message"]["content"]
    if not isinstance(content, str):
        raise ValueError("hermes answer content is not a string")
    return content
