"""An OpenAI-chat-format stand-in for the Hermes API server.

Mirrors what hermesagent.com/docs/user-guide/features/api-server documents:
`POST /v1/chat/completions` with or without `stream`, `GET /v1/models`,
`GET /health`, and `Authorization: Bearer`. Answers can be delayed, because
every real Hermes request is a full agent run. `headers[i]` holds the headers
of `requests[i]`.

Run alone with: python -m sim.fake_hermes --port 8642 --answer "你好"
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Literal
from urllib.parse import urlsplit

from pen_hub.contracts.wand import split_for_speech

FakeMode = Literal["ok", "hang", "error"]


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], config: FakeHermes) -> None:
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
        path = urlsplit(self.path).path
        config = self.server.config
        if path == "/health":
            self._send(200, {"status": "ok"})
        elif path == "/v1/models":
            self._send(200, {"object": "list", "data": [{"id": config.model, "object": "model"}]})
        else:
            self._send(404, {"error": {"message": f"no route for {path}"}})

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/v1/chat/completions":
            self._send(404, {"error": {"message": "no route for this path"}})
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        config = self.server.config
        if self.headers.get("Authorization") != f"Bearer {config.api_key}":
            self._send(401, {"error": {"message": "invalid api key"}})
            return
        config.requests.append(body)
        config.headers.append(dict(self.headers.items()))
        if config.mode == "error":
            self._send(500, {"error": {"message": "fake hermes failed on request"}})
            return
        answer = config.answer_for(_last_user_text(body))
        if config.mode == "hang":
            time.sleep(config.hang_s)
            self._send(503, {"error": {"message": "fake hermes hung"}})
            return
        if body.get("stream"):
            self._stream(answer, config.model)
        else:
            time.sleep(config.think_s + config.latency_s)
            self._send(200, _completion(answer, config.model))

    def _stream(self, answer: str, model: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        # Time before the first content piece stands in for the agent's reasoning.
        time.sleep(self.server.config.think_s)
        for piece in split_for_speech(answer, 12):
            time.sleep(self.server.config.latency_s)
            self._event(
                {
                    "id": "chatcmpl-fake",
                    "object": "chat.completion.chunk",
                    "created": 0,
                    "model": model,
                    "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}],
                }
            )
        self._event(
            {
                "id": "chatcmpl-fake",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": model,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            }
        )
        self.wfile.write(b"data: [DONE]\n\n")

    def _event(self, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False)
        self.wfile.write(f"data: {data}\n\n".encode())

    def _send(self, status: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _completion(answer: str, model: str) -> dict[str, Any]:
    return {
        "id": "chatcmpl-fake",
        "object": "chat.completion",
        "created": 0,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": answer},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def _last_user_text(body: dict[str, Any]) -> str:
    for message in reversed(body.get("messages", [])):
        if message.get("role") == "user":
            content = message.get("content")
            return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    return ""


class FakeHermes:
    def __init__(
        self,
        *,
        api_key: str = "test-key",
        model: str = "hermes-fake",
        default_answer: str = "这是假 Hermes 的默认回答。",
        rules: Sequence[tuple[str, str]] = (),
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.default_answer = default_answer
        self.rules = list(rules)
        self.mode: FakeMode = "ok"
        self.latency_s = 0.0
        self.think_s = 0.0
        self.hang_s = 30.0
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
        return f"{self.url}/v1"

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


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run a fake Hermes API server")
    parser.add_argument("--port", type=int, default=8642)
    parser.add_argument("--answer", default="我是假 Hermes。")
    parser.add_argument("--latency", type=float, default=0.0, help="seconds before each piece")
    parser.add_argument("--think", type=float, default=0.0, help="seconds before the first piece")
    args = parser.parse_args()

    fake = FakeHermes(default_answer=args.answer, api_key="test-key")
    fake.latency_s = args.latency
    fake.think_s = args.think
    fake._server = _Server(("127.0.0.1", args.port), fake)
    fake._thread = threading.Thread(target=fake._server.serve_forever, daemon=True)
    fake.start()
    print(f"fake hermes at {fake.url}/v1  (key: test-key, model: {fake.model})", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        fake.stop()
