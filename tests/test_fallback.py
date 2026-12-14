"""Behavior checks for AnthropicAgent, FallbackAgent, and build_agent."""

from __future__ import annotations

import logging
import socket
import time
import urllib.error
from collections.abc import AsyncIterator, Sequence

import httpx
import pytest

from pen_hub.config import Settings
from pen_hub.fallback import (
    ANTHROPIC_VERSION,
    PROBE_TIMEOUT_S,
    AnthropicAgent,
    FallbackAgent,
    build_agent,
)
from pen_hub.ports import ChatTurn
from sim.fake_anthropic import FakeAnthropic
from sim.fake_hermes import FakeHermes


def closed_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


@pytest.fixture
async def anthropic() -> AsyncIterator[FakeAnthropic]:
    fake = FakeAnthropic(prefix="/api/anthropic")
    fake.start()
    yield fake
    fake.stop()


@pytest.fixture
async def hermes() -> AsyncIterator[FakeHermes]:
    fake = FakeHermes()
    fake.start()
    yield fake
    fake.stop()


class StubAgent:
    """Minimal Agent double for isolating FallbackAgent behavior."""

    def __init__(
        self,
        *,
        pieces: Sequence[str] = (),
        error: Exception | None = None,
        is_healthy: bool = True,
    ) -> None:
        self._pieces = list(pieces)
        self._error = error
        self._is_healthy = is_healthy
        self.asked: list[tuple[list[ChatTurn], str]] = []
        self.health_checks = 0

    def ask(self, history: Sequence[ChatTurn], question: str) -> AsyncIterator[str]:
        return self._ask(list(history), question)

    async def _ask(self, history: list[ChatTurn], question: str) -> AsyncIterator[str]:
        self.asked.append((history, question))
        if self._error is not None:
            raise self._error
        for piece in self._pieces:
            yield piece

    async def healthy(self) -> bool:
        self.health_checks += 1
        return self._is_healthy


async def collect(agent, history: Sequence[ChatTurn], question: str) -> str:
    return "".join([piece async for piece in agent.ask(history, question)])


async def test_anthropic_agent_posts_messages_with_expected_headers_and_body(anthropic):
    anthropic.rules.append(("恐龙", "陨石撞击了地球。"))
    agent = AnthropicAgent(
        base_url=f"{anthropic.base_url}/",
        api_key=anthropic.api_key,
        model="glm-4.5-air",
        system_prompt="你是测试用的大脑。",
        timeout_s=5.0,
    )
    history = [
        ChatTurn(role="user", content="你好"),
        ChatTurn(role="assistant", content="你好呀。"),
    ]

    answer = await collect(agent, history, "恐龙为什么灭绝")

    assert answer == "陨石撞击了地球。"
    assert len(anthropic.requests) == 1
    assert anthropic.headers[0]["x-api-key"] == anthropic.api_key
    assert anthropic.headers[0]["anthropic-version"] == ANTHROPIC_VERSION
    assert anthropic.headers[0]["content-type"].startswith("application/json")
    assert anthropic.requests[0] == {
        "model": "glm-4.5-air",
        "max_tokens": 512,
        "system": "你是测试用的大脑。",
        "messages": [
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": "你好呀。"},
            {"role": "user", "content": "恐龙为什么灭绝"},
        ],
    }


async def test_anthropic_agent_joins_text_blocks_and_skips_non_text_blocks(anthropic):
    anthropic.content_blocks = [
        {"type": "thinking", "thinking": "先想一下。"},
        {"type": "text", "text": "太阳是一颗恒星。"},
        {"type": "text", "text": "它离我们很远。"},
    ]
    agent = AnthropicAgent(
        base_url=anthropic.base_url,
        api_key=anthropic.api_key,
        model="glm-4.5-air",
        system_prompt="系统提示",
        timeout_s=5.0,
    )

    answer = await collect(agent, [], "太阳是什么")

    assert answer == "太阳是一颗恒星。它离我们很远。"


async def test_anthropic_agent_raises_on_http_error_bad_payload_or_timeout(anthropic):
    agent = AnthropicAgent(
        base_url=anthropic.base_url,
        api_key=anthropic.api_key,
        model="glm-4.5-air",
        system_prompt="系统提示",
        timeout_s=0.4,
    )

    anthropic.mode = "error"
    with pytest.raises(httpx.HTTPStatusError):
        await collect(agent, [], "失败")

    anthropic.mode = "ok"
    anthropic.raw_payload = {"not_content": []}
    with pytest.raises(ValueError):
        await collect(agent, [], "坏格式")

    anthropic.raw_payload = None
    anthropic.mode = "hang"
    anthropic.hang_s = 10.0
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        await collect(agent, [], "超时")
    assert time.monotonic() - started < 1.5


async def test_anthropic_agent_healthy_probes_without_spending_tokens(anthropic):
    agent = AnthropicAgent(
        base_url=anthropic.base_url,
        api_key=anthropic.api_key,
        model="glm-4.5-air",
        system_prompt="系统提示",
        timeout_s=5.0,
    )

    # 405 on GET /v1/messages proves the host answered without calling POST.
    assert await agent.healthy() is True
    assert anthropic.requests == []

    # Wrong key (401) reads as down.
    wrong_key = AnthropicAgent(
        base_url=anthropic.base_url,
        api_key="wrong-key",
        model="glm-4.5-air",
        system_prompt="",
        timeout_s=5.0,
    )
    assert await wrong_key.healthy() is False

    # 500 reads as down.
    anthropic.mode = "error"
    assert await agent.healthy() is False

    # Connection refused reads as down at once, not through the system proxy.
    dead = AnthropicAgent(
        base_url=f"http://127.0.0.1:{closed_port()}",
        api_key="fake-key",
        model="glm-4.5-air",
        system_prompt="",
        timeout_s=5.0,
    )
    started = time.monotonic()
    assert await dead.healthy() is False
    assert time.monotonic() - started < 1.0

    # Hanging host times out within PROBE_TIMEOUT_S.
    anthropic.mode = "hang"
    anthropic.hang_s = 15.0
    started = time.monotonic()
    assert await agent.healthy() is False
    assert time.monotonic() - started < PROBE_TIMEOUT_S + 1.0


async def test_fallback_agent_returns_primary_and_skips_secondary_when_primary_works():
    primary = StubAgent(pieces=["主大脑回答。"])
    secondary = StubAgent(pieces=["备用大脑回答。"])
    agent = FallbackAgent(primary=primary, secondary=secondary, budget_s=5.0)

    answer = await collect(agent, [], "你好")

    assert answer == "主大脑回答。"
    assert len(primary.asked) == 1
    assert secondary.asked == []


async def test_fallback_agent_fails_over_on_primary_exception_and_logs_warning(caplog):
    primary = StubAgent(error=ConnectionError("refused"))
    secondary = StubAgent(pieces=["备用大脑回答。"])
    agent = FallbackAgent(primary=primary, secondary=secondary, budget_s=5.0)

    with caplog.at_level(logging.WARNING, logger="pen_hub.fallback"):
        answer = await collect(agent, [], "你好")

    assert answer == "备用大脑回答。"
    assert len(secondary.asked) == 1
    assert any("refused" in record.getMessage() for record in caplog.records)


async def test_fallback_agent_fails_over_when_primary_yields_only_whitespace(caplog):
    primary = StubAgent(pieces=["   ", "\n\t"])
    secondary = StubAgent(pieces=["备用大脑来救场。"])
    agent = FallbackAgent(primary=primary, secondary=secondary, budget_s=5.0)

    with caplog.at_level(logging.WARNING, logger="pen_hub.fallback"):
        answer = await collect(agent, [], "你好")

    assert answer == "备用大脑来救场。"
    assert len(secondary.asked) == 1
    assert any("nothing to say" in record.getMessage() for record in caplog.records)


async def test_fallback_agent_bounds_primary_and_secondary_together_inside_budget(
    hermes, anthropic
):
    hermes.mode = "hang"
    hermes.hang_s = 10.0
    anthropic.mode = "hang"
    anthropic.hang_s = 10.0
    settings = Settings(
        hermes_base_url=hermes.base_url,
        hermes_api_key=hermes.api_key,
        turn_budget_s=1.2,
        fallback_base_url=anthropic.base_url,
        fallback_api_key=anthropic.api_key,
        fallback_after_s=0.4,
    )

    started = time.monotonic()
    with pytest.raises(TimeoutError):
        await collect(build_agent(settings), [], "两个都卡住")
    waited = time.monotonic() - started

    assert len(anthropic.requests) == 1
    assert 1.0 <= waited < 1.8


async def test_fallback_agent_propagates_secondary_exception_when_both_fail():
    primary = StubAgent(error=TimeoutError("hermes timed out"))
    secondary = StubAgent(error=RuntimeError("fallback 500"))
    agent = FallbackAgent(primary=primary, secondary=secondary, budget_s=5.0)

    with pytest.raises(RuntimeError, match="fallback 500"):
        await collect(agent, [], "你好")


async def test_anthropic_agent_runs_wsa_search_on_tool_use_and_skips_it_when_disabled():
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    llm_calls: list[dict] = []
    wsa_calls: list[tuple[str, dict]] = []

    class FakeWsa(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            wsa_calls.append((self.headers.get("Authorization", ""), body))
            page = json.dumps(
                {"date": "2026-12-14", "title": "北京天气", "passage": "晴，最高-1度"},
                ensure_ascii=False,
            )
            reply = json.dumps({"Response": {"Pages": [page]}}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def log_message(self, *args):
            pass

    class FakeToolLlm(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            llm_calls.append(body)
            if len(llm_calls) == 1:
                payload = {
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "call_wsa_1",
                            "name": "web_search",
                            "input": {"query": "北京今天天气", "realtime": True},
                        }
                    ]
                }
            else:
                payload = {"content": [{"type": "text", "text": "北京今天晴，最高零下1度。"}]}
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    wsa_srv = HTTPServer(("127.0.0.1", 0), FakeWsa)
    llm_srv = HTTPServer(("127.0.0.1", 0), FakeToolLlm)
    threading.Thread(target=wsa_srv.serve_forever, daemon=True).start()
    threading.Thread(target=llm_srv.serve_forever, daemon=True).start()
    try:
        agent = AnthropicAgent(
            base_url=f"http://127.0.0.1:{llm_srv.server_port}",
            api_key="k-glm",
            model="glm-4.5-air",
            system_prompt="儿童提示",
            timeout_s=5.0,
            wsa_api_key="k-wsa",
            wsa_base_url=f"http://127.0.0.1:{wsa_srv.server_port}/SearchPro",
        )
        answer = await collect(agent, [], "今天北京天气怎么样？")

        assert answer == "北京今天晴，最高零下1度。"
        assert len(llm_calls) == 2
        assert llm_calls[0]["tools"][0]["name"] == "web_search"
        assert wsa_calls == [("Bearer k-wsa", {"Query": "北京今天天气", "Cnt": 10, "Mode": 1})]
        tool_result = llm_calls[1]["messages"][-1]["content"][0]
        assert tool_result["type"] == "tool_result"
        assert tool_result["tool_use_id"] == "call_wsa_1"
        assert "最高-1度" in tool_result["content"]

        # When allow_search=False (translation path), build_agent passes no WSA key.
        no_search = build_agent(
            Settings(
                fallback_base_url=f"http://127.0.0.1:{llm_srv.server_port}",
                fallback_api_key="k-glm",
                wsa_api_key="k-wsa",
            ),
            allow_search=False,
        )
        assert isinstance(no_search, FallbackAgent)
        assert isinstance(no_search._secondary, AnthropicAgent)
        assert no_search._secondary._wsa_api_key == ""
    finally:
        wsa_srv.shutdown()
        llm_srv.shutdown()


async def test_fallback_agent_healthy_checks_primary_first_then_secondary():
    up_primary = StubAgent(is_healthy=True)
    down_secondary = StubAgent(is_healthy=False)
    assert (
        await FallbackAgent(primary=up_primary, secondary=down_secondary, budget_s=5.0).healthy()
        is True
    )
    assert down_secondary.health_checks == 0

    down_primary = StubAgent(is_healthy=False)
    up_secondary = StubAgent(is_healthy=True)
    assert (
        await FallbackAgent(primary=down_primary, secondary=up_secondary, budget_s=5.0).healthy()
        is True
    )
    assert up_secondary.health_checks == 1

    both_down = FallbackAgent(
        primary=StubAgent(is_healthy=False),
        secondary=StubAgent(is_healthy=False),
        budget_s=5.0,
    )
    assert await both_down.healthy() is False


async def test_build_agent_does_not_fail_over_when_fallback_settings_are_incomplete(
    hermes, anthropic
):
    hermes.mode = "error"
    only_url = Settings(
        hermes_base_url=hermes.base_url,
        hermes_api_key=hermes.api_key,
        fallback_base_url=anthropic.base_url,
        fallback_api_key="",
    )
    only_key = Settings(
        hermes_base_url=hermes.base_url,
        hermes_api_key=hermes.api_key,
        fallback_base_url="",
        fallback_api_key=anthropic.api_key,
    )

    for settings in (only_url, only_key):
        with pytest.raises(urllib.error.HTTPError):
            await collect(build_agent(settings), [], "你好")

    assert anthropic.requests == []


async def test_build_agent_honors_session_id_override_and_clamps_failover_to_budget(
    hermes, anthropic
):
    settings = Settings(
        hermes_base_url=hermes.base_url,
        hermes_api_key=hermes.api_key,
        hermes_session_id="pen-hub:main",
        turn_budget_s=2.0,
        fallback_base_url=anthropic.base_url,
        fallback_api_key=anthropic.api_key,
        fallback_model="glm-4.5-air",
        fallback_after_s=12.0,
    )
    agent = build_agent(settings, system_prompt="翻译提示", timeout_s=1.0, session_id="")

    # Primary succeeds without session header when session_id="" was passed.
    hermes.rules.append(("早上好", "Good morning"))
    assert await collect(agent, [], "早上好") == "Good morning"
    assert "X-Hermes-Session-Id" not in hermes.headers[-1]
    assert anthropic.requests == []

    # When Hermes hangs longer than budget (and fallback_after_s >= budget),
    # the clamped primary timeout stops inside budget without firing a late fallback call.
    hermes.mode = "hang"
    hermes.hang_s = 10.0
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        await collect(agent, [], "卡住了")
    waited = time.monotonic() - started
    assert 0.8 <= waited < 1.8
    assert anthropic.requests == []
