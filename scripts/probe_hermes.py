"""Measure a Hermes API server the way pen-hub and the revival gateway use it.

The key comes from HERMES_API_KEY. A report is printed and, with `--out`, also
written as JSON. Every chat request is a full agent run on the server, so the
default request counts are small.

Usage:
    HERMES_API_KEY=... uv run python scripts/probe_hermes.py --base-url http://192.168.50.203:8642/v1
    ... --only stream,tools    # re-measure some sections only
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import statistics
import time
from typing import Any
from urllib.parse import urlsplit

# Verbatim from vibe-coding-wand sogou-revival/sogou_revival_server.py:631-635 and :702-706,
# so this measures what the gateway actually sends.
QA_SYSTEM = (
    "你是糖猫词典笔里的智能语音百科助手（由 Vibe Coding Wand 本地复活驱动）。"
    "请用简洁、准确、生动易懂的纯文本回答用户问题，不要使用 Markdown 符号（不要 *、#、反引号），"
    "字数控制在 30 到 95 个汉字以内，非常适合小屏幕阅读和语音朗读。"
)
INTERPRETER_SYSTEM = (
    "You are a professional real-time interpreter translating from "
    "Simplified Chinese (zh-cmn-Hans-CN) to English (en-US). "
    "Output ONLY the translated text with natural punctuation, no explanations or quotes."
)

# The gateway gives up after this many seconds and answers from its offline fallback.
GATEWAY_QA_TIMEOUT_S = 10.0
GATEWAY_MT_TIMEOUT_S = 8.0

QUESTIONS = [
    "恐龙为什么会灭绝？",
    "天空为什么是蓝色的？",
    "人为什么要睡觉？",
    "水的沸点是多少摄氏度？",
    "什么是人工智能？",
    "现在几点了？",
]
STREAM_QUESTIONS = ["恐龙为什么会灭绝？", "帮我比较一下微波炉和烤箱的优缺点", "背一首静夜思"]
TRANSLATIONS = [
    "你好，很高兴认识你！",
    "今天天气真不错，我们去公园散步吧。",
    "请问最近的地铁站在哪里？",
]
SECTIONS = ("qa", "stream", "session", "interpret", "tools", "errors")
DISCOVERY_PATHS = ("/v1/toolsets", "/v1/skills", "/v1/capabilities")

_HAN = re.compile(r"[\u4e00-\u9fff]")
_MARKDOWN = re.compile(r"[#*`]")


class Hermes:
    def __init__(self, base_url: str, key: str, timeout: float) -> None:
        parts = urlsplit(base_url)
        self.path = parts.path.rstrip("/")
        self.make = (
            http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        )
        self.host, self.port, self.timeout = parts.hostname, parts.port, timeout
        self.key = key

    def call(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        auth: str | None = "",
        session: str | None = None,
        hold_open: bool = False,
    ) -> tuple[int, dict[str, str], Any, float]:
        """One request on its own connection. `auth=None` sends no key.

        Returns the status, headers, body and either the seconds it took, or, with
        `hold_open`, the open response and the perf_counter reading when it was sent.
        """
        headers = {"Content-Type": "application/json"}
        if auth is not None:
            headers["Authorization"] = f"Bearer {self.key if auth == '' else auth}"
        if session:
            headers["X-Hermes-Session-Id"] = session
        payload = None if body is None else json.dumps(body, ensure_ascii=False).encode()
        # A fresh connection each time: a streamed body that is not drained to the end
        # would otherwise leave bytes behind for the next request.
        conn = self.make(self.host, self.port, timeout=self.timeout)
        started = time.perf_counter()
        conn.request(method, self.path + path, body=payload, headers=headers)
        response = conn.getresponse()
        if hold_open:
            return response.status, dict(response.getheaders()), response, started
        raw = response.read()
        conn.close()
        return response.status, dict(response.getheaders()), raw, time.perf_counter() - started


def content_of(payload: dict[str, Any]) -> str:
    content = payload["choices"][0]["message"].get("content")
    return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)


def stream_facts(response: Any) -> dict[str, Any]:
    """Collect the SSE stream. Times are perf_counter readings, not durations."""
    events: list[tuple[float, dict[str, Any]]] = []
    comments = 0
    while True:
        line = response.readline()
        if not line:
            break
        if line.startswith(b"data: "):
            data = line[6:].strip()
            if data == b"[DONE]":
                break
            events.append((time.perf_counter(), json.loads(data)))
        elif line.startswith(b":"):
            comments += 1
    if not events:
        return {"events": 0}
    kinds: set[str] = set()
    pieces = []
    first_content: float | None = None
    for at, event in events:
        if "choices" not in event:
            kinds.add(str(event.get("type", "unknown")))
            continue
        for choice in event["choices"]:
            delta = choice.get("delta") or {}
            text = delta.get("content")
            if text:
                pieces.append(text)
                if first_content is None:
                    first_content = at
            kinds.update(key for key in delta if delta[key] and key != "content")
            if choice.get("finish_reason"):
                kinds.add(f"finish:{choice['finish_reason']}")
    return {
        "events": len(events),
        "comments": comments,
        "kinds": sorted(kinds),
        "pieces": len(pieces),
        "text": "".join(pieces),
        "first_event_s": events[0][0],
        "first_content_s": first_content,
        "last_event_s": events[-1][0],
    }


def chat(
    hermes: Hermes,
    system: str,
    text: str,
    *,
    stream: bool = False,
    session: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": "hermes-agent",
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
        "temperature": 0.4,
        "max_tokens": 260,
        "stream": stream,
    }
    if not stream:
        status, headers, raw, seconds = hermes.call(
            "POST", "/chat/completions", body, session=session
        )
        facts: dict[str, Any] = {"status": status, "seconds": seconds}
        if status == 200:
            payload = json.loads(raw)
            answer = content_of(payload)
            facts.update(
                answer=answer,
                han_chars=len(_HAN.findall(answer)),
                markdown=bool(_MARKDOWN.search(answer)),
                finish=payload["choices"][0].get("finish_reason"),
                message_keys=sorted(payload["choices"][0]["message"]),
            )
        else:
            facts["body"] = raw[:300].decode(errors="replace")
        facts["session_header"] = headers.get("X-Hermes-Session-Id")
        return facts

    status, headers, response, sent_at = hermes.call(
        "POST", "/chat/completions", body, session=session, hold_open=True
    )
    facts = {"status": status}
    if status != 200:
        facts["body"] = response.read()[:300]
        return facts
    facts.update(stream_facts(response))
    for key in ("first_event_s", "first_content_s", "last_event_s"):
        if facts.get(key) is not None:
            facts[key] = round(facts[key] - sent_at, 2)
    facts["total_s"] = facts["last_event_s"]
    facts["han_chars"] = len(_HAN.findall(facts["text"]))
    facts["markdown"] = bool(_MARKDOWN.search(facts["text"]))
    facts["session_header"] = headers.get("X-Hermes-Session-Id")
    return facts


def probe(base_url: str, key: str, sections: list[str], quick: bool) -> dict[str, Any]:
    hermes = Hermes(base_url, key, timeout=240.0)
    report: dict[str, Any] = {"base_url": base_url}

    status, _, raw, seconds = hermes.call("GET", "/health", auth=None)
    report["health"] = {
        "status": status,
        "seconds": round(seconds, 3),
        "body": raw[:200].decode(errors="replace"),
    }
    status, _, raw, _ = hermes.call("GET", "/models", auth="")
    report["models"] = (
        [m["id"] for m in json.loads(raw)["data"]] if status == 200 else {"status": status}
    )
    report["auth"] = {
        "no_key": hermes.call("GET", "/models", auth=None)[0],
        "wrong_key": hermes.call("GET", "/models", auth="sk-hermes-wrong")[0],
    }

    if "qa" in sections:
        questions = QUESTIONS[:2] if quick else QUESTIONS
        report["qa"] = [chat(hermes, QA_SYSTEM, q) for q in questions]
        report["qa_seconds"] = [round(f["seconds"], 2) for f in report["qa"] if f["status"] == 200]
    if "stream" in sections:
        stream_questions = STREAM_QUESTIONS[:1] if quick else STREAM_QUESTIONS
        report["stream"] = [chat(hermes, QA_SYSTEM, q, stream=True) for q in stream_questions]
    if "session" in sections:
        session = f"penhub-probe-{int(time.time())}"
        first = chat(
            hermes,
            "只照用户说的做。",
            "我心里想了一个数字，是 47。不用猜，只回复“好的”。",
            session=session,
        )
        again = chat(
            hermes, "只照用户说的做。", "我刚才心里想的数字是几？只回复数字。", session=session
        )
        fresh = chat(hermes, "只照用户说的做。", "我刚才心里想的数字是几？只回复数字。")
        report["session"] = {"first": first, "again": again, "fresh": fresh}
    if "interpret" in sections:
        report["interpret"] = [chat(hermes, INTERPRETER_SYSTEM, t) for t in TRANSLATIONS]
    if "tools" in sections:
        # The documented discovery endpoints are missing on some builds, so ask the agent too.
        report["discovery"] = {path: hermes.call("GET", path)[0] for path in DISCOVERY_PATHS}
        report["tools_ask"] = chat(
            hermes, "只照用户说的做，不调用任何工具。", "你现在可以调用哪些工具？每行只写一个名字。"
        )
    if "errors" in sections:
        body = {"model": "no-such-model", "messages": [{"role": "user", "content": "hi"}]}
        status, _, raw, _ = hermes.call("POST", "/chat/completions", body)
        report["unknown_model"] = {"status": status, "body": raw[:200].decode(errors="replace")}
        status, _, raw, _ = hermes.call(
            "POST", "/chat/completions", {"model": "hermes-agent", "messages": []}
        )
        report["empty_messages"] = {"status": status, "body": raw[:200].decode(errors="replace")}
    return report


def stats(seconds: list[float]) -> str:
    if not seconds:
        return "no successful calls"
    return (
        f"median {statistics.median(seconds):.1f} s, max {max(seconds):.1f} s, "
        f"min {min(seconds):.1f} s, n={len(seconds)}"
    )


def one_line(text: Any, width: int) -> str:
    return str(text).replace("|", "/").replace("\n", " ")[:width]


def over(facts: list[dict[str, Any]], limit: float) -> str:
    """How many successful calls ran past the gateway's timeout for that path."""
    ok = [f for f in facts if f["status"] == 200]
    return f"{sum(f['seconds'] > limit for f in ok)} of {len(ok)}"


def render(report: dict[str, Any]) -> str:
    health, auth = report["health"], report["auth"]
    lines = [
        f"Hermes probe of {report['base_url']}",
        "",
        "## Reachability and auth",
        f"- health: HTTP {health['status']} in {health['seconds']} s, body {health['body']}",
        f"- models: {report['models']}",
        f"- no key -> HTTP {auth['no_key']}, wrong key -> HTTP {auth['wrong_key']}",
    ]
    if "qa" in report:
        lines += [
            "",
            "## Chat, not streamed (the revival gateway's path)",
            "| question | s | han chars | markdown | finish | answer |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for question, facts in zip(QUESTIONS, report["qa"], strict=True):
            if facts["status"] == 200:
                markdown = "yes" if facts["markdown"] else "no"
                lines.append(
                    f"| {question} | {facts['seconds']:.1f} | {facts['han_chars']} | "
                    f"{markdown} | {facts['finish']} | {one_line(facts['answer'], 60)} |"
                )
            else:
                lines.append(f"| {question} | - | - | - | HTTP {facts['status']} | - |")
        message_keys = sorted(
            {k for f in report["qa"] if f["status"] == 200 for k in f["message_keys"]}
        )
        lines += [
            "",
            f"- {stats(report['qa_seconds'])}",
            f"- past the gateway's {GATEWAY_QA_TIMEOUT_S:.0f} s timeout, "
            f"after which it falls back to a canned answer: "
            f"{over(report['qa'], GATEWAY_QA_TIMEOUT_S)}",
            f"- message keys: {message_keys}",
        ]
    if "stream" in report:
        lines += [
            "",
            "## Chat, streamed (pen-hub's path)",
            "| question | first content s | total s | pieces | other events | answer |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for question, facts in zip(STREAM_QUESTIONS, report["stream"], strict=True):
            if facts["status"] == 200 and facts.get("events"):
                others = ", ".join(k for k in facts["kinds"] if not k.startswith("finish"))
                lines.append(
                    f"| {question[:16]} | {facts.get('first_content_s')} | {facts['total_s']} | "
                    f"{facts['pieces']} | {others} | {one_line(facts['text'], 40)} |"
                )
            else:
                lines.append(f"| {question[:16]} | - | - | - | HTTP {facts['status']} | - |")
        firsts = [
            f["first_content_s"] for f in report["stream"] if f.get("first_content_s") is not None
        ]
        lines += ["", f"- time to first spoken piece: {stats(firsts)}"]
    if "session" in report:
        s = report["session"]
        again, fresh = s["again"].get("answer", ""), s["fresh"].get("answer", "")
        lines += [
            "",
            "## Session header",
            f"- same X-Hermes-Session-Id twice, second answer recalls 47: {'47' in again}",
            f"- the same question without the header recalls 47: {'47' in fresh}",
            f"- answers: first {s['first'].get('answer', '')!r}, again {again!r}, fresh {fresh!r}",
            f"- session id echoed: first {s['first'].get('session_header')}, "
            f"again {s['again'].get('session_header')}, fresh {s['fresh'].get('session_header')}",
        ]
    if "interpret" in report:
        lines += [
            "",
            "## Interpreter prompt (the gateway's translation path)",
            "| s | answer |",
            "| --- | --- |",
        ]
        for facts in report["interpret"]:
            lines.append(
                f"| {facts['seconds']:.1f} | {facts.get('answer', facts.get('body', ''))[:60]!r} |"
            )
        ok_mt = [f["seconds"] for f in report["interpret"] if f["status"] == 200]
        lines += [
            "",
            f"- {stats(ok_mt)}",
            f"- past the gateway's {GATEWAY_MT_TIMEOUT_S:.0f} s timeout: "
            f"{over(report['interpret'], GATEWAY_MT_TIMEOUT_S)}",
        ]
    if "tools_ask" in report:
        asked = report["tools_ask"].get("answer", "")
        named = "ha_" in asked or "homeassistant" in asked.lower()
        lines += ["", "## Server-side tools and skills"]
        lines += [f"- GET {path} -> HTTP {status}" for path, status in report["discovery"].items()]
        lines += [
            f"- the agent's own list of its tools (HTTP {report['tools_ask']['status']}):",
            *[f"  - {line}" for line in asked.splitlines()[:40]],
            f"- it names a Home Assistant tool: {'yes' if named else 'no'}",
        ]
    if "unknown_model" in report:
        lines += [
            "",
            "## Errors",
            f"- unknown model -> {report['unknown_model']}",
            f"- empty messages -> {report['empty_messages']}",
        ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure a Hermes API server")
    parser.add_argument("--base-url", default="http://127.0.0.1:8642/v1")
    parser.add_argument(
        "--quick", action="store_true", help="fewer questions per section, for a smoke test"
    )
    parser.add_argument(
        "--only", default="all", help=f"comma-separated sections, or all: {', '.join(SECTIONS)}"
    )
    parser.add_argument("--out", help="also write the raw report as JSON to this path")
    args = parser.parse_args()
    key = os.environ.get("HERMES_API_KEY")
    if not key:
        raise SystemExit("set HERMES_API_KEY")
    sections = list(SECTIONS) if args.only == "all" else args.only.split(",")
    report = probe(args.base_url, key, sections, args.quick)
    print(render(report))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
