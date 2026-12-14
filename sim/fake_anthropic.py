"""An Anthropic-Messages-format stand-in for a fallback LLM (such as GLM over Anthropic API).

Mirrors POST {prefix}/v1/messages with `x-api-key`, `anthropic-version`,
`model`, `max_tokens`, `system`, and `messages`. `headers[i]` holds the
lowercased headers of `requests[i]`. GET on `/v1/messages` returns 405 in `ok`
mode (the way real Anthropic endpoints answer GET without spending tokens),
500 in `error` mode, and sleeps `hang_s` in `hang` mode.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Literal
from urllib.parse import urlsplit

FakeMode = Literal["ok", "hang", "error"]


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], config: FakeAnthropic) -> None:
        self.config = config
        super().__init__(address, _Handler)

    def handle_error(self, request: Any, client_address: Any) -> None:
        # A client giving up on a hung request is the point of "hang", not an error.
        pass


class _Handler(BaseHTTPRequestHandler):
    server: _Server  # type: ignore[override]

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def do_GET(self) -> None:
        config = self.server.config
        if config.mode == "hang":
            time.sleep(config.hang_s)
            self._send(503, {"type": "error", "error": {"message": "fake anthropic hung"}})
            return
        if config.mode == "error":
            self._send(500, {"type": "error", "error": {"message": "fake anthropic failed"}})
            return
        headers = {k.lower(): v for k, v in self.headers.items()}
        if headers.get("x-api-key") != config.api_key:
            self._send(
                401,
                {
                    "type": "error",
                    "error": {"type": "authentication_error", "message": "invalid x-api-key"},
                },
            )
            return
        # Real Anthropic-compatible endpoints reject GET /v1/messages with 405
        # without spending tokens; any other path is 404.
        if urlsplit(self.path).path == f"{config.prefix}/v1/messages":
            self._send(405, {"type": "error", "error": {"message": "method not allowed"}})
        else:
            self._send(404, {"type": "error", "error": {"message": "not found"}})

    def do_POST(self) -> None:
        config = self.server.config
        if urlsplit(self.path).path != f"{config.prefix}/v1/messages":
            self._send(404, {"type": "error", "error": {"message": "no route for this path"}})
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length))
        headers = {k.lower(): v for k, v in self.headers.items()}
        if headers.get("x-api-key") != config.api_key:
            self._send(
                401,
                {
                    "type": "error",
                    "error": {"type": "authentication_error", "message": "invalid x-api-key"},
                },
            )
            return
        if not headers.get("anthropic-version"):
            self._send(
                400,
                {
                    "type": "error",
                    "error": {
                        "type": "invalid_request_error",
                        "message": "missing anthropic-version",
                    },
                },
            )
            return
        config.requests.append(body)
        config.headers.append(headers)
        if config.mode == "error":
            self._send(
                500,
                {
                    "type": "error",
                    "error": {"type": "api_error", "message": "fake anthropic failed on request"},
                },
            )
            return
        if config.mode == "hang":
            time.sleep(config.hang_s)
            self._send(
                503,
                {
                    "type": "error",
                    "error": {"type": "overloaded_error", "message": "fake anthropic hung"},
                },
            )
            return
        if config.latency_s:
            time.sleep(config.latency_s)
        if config.raw_payload is not None:
            self._send(200, config.raw_payload)
            return
        answer = config.answer_for(_last_user_text(body))
        blocks = (
            list(config.content_blocks)
            if config.content_blocks is not None
            else [{"type": "text", "text": answer}]
        )
        self._send(200, _message(blocks, body.get("model", config.model)))

    def _send(self, status: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _message(blocks: list[dict[str, Any]], model: str) -> dict[str, Any]:
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": blocks,
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 0, "output_tokens": 0},
    }


def _last_user_text(body: dict[str, Any]) -> str:
    for message in reversed(body.get("messages", [])):
        if message.get("role") == "user":
            content = message.get("content")
            return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    return ""


class FakeAnthropic:
    def __init__(
        self,
        *,
        api_key: str = "fake-fallback-key",
        model: str = "glm-4.5-air",
        prefix: str = "",
        default_answer: str = "这是备用大脑的默认回答。",
        rules: Sequence[tuple[str, str]] = (),
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.prefix = prefix.rstrip("/")
        self.default_answer = default_answer
        self.rules = list(rules)
        self.mode: FakeMode = "ok"
        self.latency_s = 0.0
        self.hang_s = 30.0
        self.content_blocks: list[dict[str, Any]] | None = None
        self.raw_payload: dict[str, Any] | None = None
        self.requests: list[dict[str, Any]] = []
        self.headers: list[dict[str, str]] = []
        self._server = _Server(("127.0.0.1", 0), self)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    @property
    def base_url(self) -> str:
        return f"{self.url}{self.prefix}"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def answer_for(self, text: str) -> str:
        for needle, answer in self.rules:
            if needle in text:
                return answer
        return self.default_answer
