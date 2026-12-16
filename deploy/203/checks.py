"""deploy/203/checks.py — the live checks of a deploy: what the pen, the stock app
and a parent ask of the server, each asked once, with the answer printed.

    deploy/203/checks.py                 the hub on http://127.0.0.1:8790, the gateway on 80 and 443
    deploy/203/checks.py --base http://127.0.0.1:8795 --no-write
                                        another instance of the hub; no memo is filed
    deploy/203/checks.py --fallback      and first a second instance of the release, with Hermes
                                        out of reach: the fallback brain answers
    deploy/203/checks.py --pages         and first a second instance of the release, signed into
                                        with a passphrase made here: the owner's five pages

The API token is read from ~/pen-hub/shared/env and never printed, and the
output is scanned for the values of that file's keys, tokens and hashes before
the script exits. Each line is `[ok]`, `[FAIL]` or `[note]`, with the status,
the seconds and the answer. The exit status is 0 when no line is `[FAIL]`.

The owner's passphrase is nobody's here but the owner's, so on the hub itself
only the lock is checked. `--pages` reads the pages on a second instance that
differs from the hub in its ports and in holding a passphrase made for the
moment; the passphrase, its hash and the cookie are never printed either.

The memo the check files stays: one line in data/memos.jsonl with the fixture's
words, and no door takes a memo out again. `--no-write` leaves the memo and the
lookups alone.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import http.client
import json
import os
import re
import secrets
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.parse
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path.home() / "pen-hub"
ENV_FILE = ROOT / "shared" / "env"
CERTS = ROOT / "shared" / "data" / "revival-certs"
FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
FRAME_BYTES = 640 * 480 * 3 // 2
BROWSER = "Mozilla/5.0 (the check of a deploy)"
PROGRAM = "pen-hub-deploy-check"
GATEWAY = "api.zhiyin.sogou.com"
OCTET = {"Content-Type": "application/octet-stream"}
WAV = {"Content-Type": "audio/wav"}
ANSWER_MAX_CHARS = 200
EXPECTED_HEARD = {
    "shiji_dian.wav": "现在几点",
    "mingtian_mai_niunai.wav": "明天买牛奶",
    "konglong_weishenme_miejue.wav": "恐龙为什么会灭绝",
}
SENTENCES = (
    ("今天天气真好，我们去公园玩吧。", "zh-cmn-Hans-CN", "en-US"),
    ("请问洗手间在哪里？", "zh-cmn-Hans-CN", "ja-JP"),
    ("我想喝一杯水。", "zh-cmn-Hans-CN", "fr-FR"),
    ("Where is the library?", "en-US", "zh-cmn-Hans-CN"),
)
SPOKEN = {
    "zh-cmn-Hans-CN": "你好，很高兴认识你。",
    "en-US": "Hello, nice to meet you.",
    "ja-JP": "こんにちは。",
    "fr-FR": "Bonjour.",
}
# What the hub and the gateway say when the brain did not answer: an answer
# that starts with one of these is a failure, whatever its status.
FAILURE_MARKS = (
    "家里的大脑",
    "The brain at home",
    "家の脳が今",
    "Le cerveau de la maison",
)
SECRET_MARKS = ("KEY", "TOKEN", "PASSWORD", "SECRET", "HASH")
FALLBACK_PORTS = {
    "PEN_HUB_HTTP_PORT": "8795",
    "PEN_HUB_TCP_PORT": "8768",
    "PEN_HUB_DISCOVERY_UDP_PORT": "8769",
}
DEAD_HERMES = "http://127.0.0.1:9/v1"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@dataclass
class Answer:
    status: int
    body: bytes
    headers: dict[str, str]
    seconds: float

    def as_dict(self) -> dict:
        """The body as a JSON object; {} when it is not one."""
        try:
            value = json.loads(self.body)
        except ValueError:
            return {}
        return value if isinstance(value, dict) else {}

    def shown(self, width: int = 220) -> str:
        text = self.body.decode("utf-8", "replace").replace("\n", " ")
        return text[:width] + ("…" if len(text) > width else "")


def call(
    method: str,
    url: str,
    *,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    token: str | None = None,
    ua: str = PROGRAM,
    ca: Path | None = None,
    timeout: float = 65.0,
) -> Answer:
    """One request, answered as it came: a redirect is not followed."""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    path = parts.path + (f"?{parts.query}" if parts.query else "")
    head = {"User-Agent": ua, **(headers or {})}
    if token:
        head["Authorization"] = f"Bearer {token}"
    started = time.perf_counter()
    if parts.scheme == "https":
        # The name is checked as the pen checks it; the bytes go to this machine.
        context = ssl.create_default_context(cafile=str(ca) if ca else None)
        port = parts.port or 443
        conn: http.client.HTTPConnection = http.client.HTTPSConnection(
            host, port, context=context, timeout=timeout
        )
        conn.sock = context.wrap_socket(
            socket.create_connection(("127.0.0.1", port), timeout=timeout), server_hostname=host
        )
    else:
        conn = http.client.HTTPConnection(host, parts.port or 80, timeout=timeout)
    try:
        conn.request(method, path, body=body, headers=head)
        response = conn.getresponse()
        data = response.read()
        answer = Answer(
            response.status,
            data,
            {key.lower(): value for key, value in response.getheaders()},
            time.perf_counter() - started,
        )
    finally:
        conn.close()
    return answer


def json_call(method: str, url: str, payload: object, **options: object) -> Answer:
    """A JSON body as `body`, with the headers given beside the content type."""
    body = json.dumps(payload, ensure_ascii=False).encode()
    extra = options.pop("headers", None) or {}
    headers = {"Content-Type": "application/json", **extra}
    return call(method, url, body=body, headers=headers, **options)  # type: ignore[arg-type]


def openssl(*args: str) -> str:
    return subprocess.run(["openssl", *args], capture_output=True, text=True, check=True).stdout


def wav(name: str) -> bytes:
    return (FIXTURES / "asr" / name).read_bytes()


def failed(text: str) -> bool:
    return not text.strip() or text.startswith(FAILURE_MARKS)


class Report:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.failed = 0
        self.ok = 0
        self.forbidden: list[str] = []  # made here for a moment; never in the output either

    def say(self, text: str = "") -> None:
        for line in text.splitlines() or [""]:
            self.lines.append(line)
            print(line, flush=True)

    def check(self, passed: bool, what: str, detail: str) -> None:
        self.ok += bool(passed)
        self.failed += not passed
        self.say(f"[{'ok' if passed else 'FAIL'}] {what}: {detail}")

    def note(self, what: str, detail: str) -> None:
        self.say(f"[note] {what}: {detail}")


def shell_env(path: Path) -> dict[str, str]:
    """The settings the environment file defines, as run-service.sh reads them:
    name to value. The shell's own environment is left out."""
    lines = path.read_text(encoding="utf-8").splitlines()
    names = {line.split("=", 1)[0] for line in lines if "=" in line and not line.startswith("#")}
    done = subprocess.run(
        ["sh", "-c", 'set -a; . "$1"; env -0', "sh", str(path)], capture_output=True, check=True
    )
    pairs = {}
    for entry in done.stdout.decode("utf-8").split("\0"):
        if "=" in entry:
            name, _, value = entry.partition("=")
            if name in names:
                pairs[name] = value
    return pairs


def hub_door(report: Report, base: str, token: str) -> None:
    report.say()
    report.say("The hub's door")
    a = call("GET", f"{base}/healthz")
    health = a.body.decode("utf-8", "replace")
    report.check(
        a.status == 200 and health == '{"hermes": "ok"}', "GET /healthz", f"{a.status} {health}"
    )
    a = call("GET", f"{base}/api/status", token=token)
    report.check(a.status == 200 and "pen_connected" in a.as_dict(), "GET /api/status", a.shown())
    a = call("GET", f"{base}/api/status")
    report.check(a.status == 401, "GET /api/status without the token", f"{a.status} {a.shown(60)}")
    a = call("GET", f"{base}/", ua=BROWSER)
    form = "password" in a.body.decode("utf-8", "replace").lower()
    report.check(
        a.status == 200 and form,
        "GET / without a session (the login form)",
        f"{a.status}, {len(a.body)} bytes, {a.headers.get('content-type', '')}",
    )
    a = call("GET", f"{base}/login", ua=BROWSER)
    report.note("GET /login", f"{a.status}; the form is at / and posts to /login")
    for page in ("/words", "/history", "/memos", "/readaloud", "/status"):
        a = call("GET", f"{base}{page}", ua=BROWSER)
        gone = a.headers.get("location", "")
        report.check(
            a.status == 303 and gone == f"/?next={page}",
            f"GET {page} without a session",
            f"{a.status} -> {gone}",
        )
    a = call("GET", f"{base}/api/words", ua=BROWSER)
    gone = a.headers.get("location", "")
    report.check(
        a.status == 303 and gone == "/",
        "GET /api/words from a browser without a session",
        f"{a.status} -> {gone}",
    )
    a = call(
        "POST",
        f"{base}/login",
        body=b"passphrase=not-the-passphrase&next=",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        ua=BROWSER,
    )
    form = "password" in a.body.decode("utf-8", "replace").lower()
    # tests/e2e/test_backend_door.py: a wrong passphrase is the form again, with 401.
    report.check(
        a.status == 401 and form,
        "POST /login with a wrong passphrase (the form again, 401)",
        f"{a.status}, {len(a.body)} bytes",
    )


def pen_routes(report: Report, base: str, token: str, write: bool) -> None:
    report.say()
    report.say("The pen's routes")
    frame = zlib.decompress((FIXTURES / "camera" / "one_line_zh_en.nv12.zlib").read_bytes())
    a = call("POST", f"{base}/api/pen/read-photo", body=frame, headers=OCTET, token=token)
    text = a.as_dict().get("text", "")
    read = "小猫在花园里追蝴蝶" in text and "quick brown fox" in text
    report.check(
        len(frame) == FRAME_BYTES and a.as_dict().get("ok") is True and read,
        f"POST /api/pen/read-photo ({len(frame)} bytes of NV12)",
        f"{a.status} in {a.seconds:.2f} s {a.shown()}",
    )
    a = call("POST", f"{base}/api/pen/read-photo", body=frame[:-1], headers=OCTET, token=token)
    report.check(
        a.status == 422,
        "POST /api/pen/read-photo with one byte missing",
        f"{a.status} {a.shown(90)}",
    )
    a = call(
        "POST", f"{base}/api/pen/capture/not-a-capture", body=frame, headers=OCTET, token=token
    )
    report.check(
        a.status == 410,
        "POST /api/pen/capture/<id> for a capture nobody asked for",
        f"{a.status} {a.shown(90)}",
    )

    for name, expected in EXPECTED_HEARD.items():
        a = call("POST", f"{base}/api/pen/transcribe", body=wav(name), headers=WAV, token=token)
        heard = a.as_dict().get("text", "")
        report.check(
            a.status == 200 and heard == expected,
            f"POST /api/pen/transcribe ({name})",
            f"{a.status} in {a.seconds:.2f} s {a.shown()}",
        )

    a = json_call("POST", f"{base}/api/pen/ask", {"text": "恐龙为什么会灭绝？"}, token=token)
    answer = a.as_dict()
    text = answer.get("text", "")
    report.check(
        a.status == 200
        and answer.get("ok") is True
        and not failed(text)
        and len(text) <= ANSWER_MAX_CHARS,
        "POST /api/pen/ask",
        f"{a.status} in {a.seconds:.2f} s, {len(text)} characters: {text}",
    )
    report.check(
        a.seconds < 30, "POST /api/pen/ask under the 30 s a child waits", f"{a.seconds:.2f} s"
    )

    a = call(
        "POST",
        f"{base}/api/pen/voice-ask",
        body=wav("konglong_weishenme_miejue.wav"),
        headers=WAV,
        token=token,
    )
    answer = a.as_dict()
    question, text = answer.get("question", ""), answer.get("text", "")
    asked = EXPECTED_HEARD["konglong_weishenme_miejue.wav"]
    report.check(
        a.status == 200 and answer.get("ok") is True and question == asked and not failed(text),
        "POST /api/pen/voice-ask",
        f"{a.status} in {a.seconds:.2f} s, heard {question!r}, {len(text)} characters: {a.shown()}",
    )

    for spoken, source, target in SENTENCES:
        codes = f"{source[:2]}->{target[:2]}"
        a = json_call(
            "POST",
            f"{base}/api/pen/translate",
            {"text": spoken, "source": source[:2], "target": target[:2]},
            token=token,
        )
        answer = a.as_dict()
        out = answer.get("text", "")
        report.check(
            a.status == 200 and answer.get("ok") is True and not failed(out) and out != spoken,
            f"POST /api/pen/translate {codes}",
            f"{a.status} in {a.seconds:.2f} s {a.shown()}",
        )

    a = call(
        "POST",
        f"{base}/api/pen/voice-translate?source=zh&target=en",
        body=wav("mingtian_mai_niunai.wav"),
        headers=WAV,
        token=token,
    )
    answer = a.as_dict()
    heard, out = answer.get("heard", ""), answer.get("text", "")
    report.check(
        a.status == 200
        and answer.get("ok") is True
        and heard == EXPECTED_HEARD["mingtian_mai_niunai.wav"]
        and not failed(out),
        "POST /api/pen/voice-translate?source=zh&target=en",
        f"{a.status} in {a.seconds:.2f} s {a.shown()}",
    )

    if not write:
        report.note("POST /api/pen/voice-memo and /api/pen/lookups", "not asked (--no-write)")
    else:
        memo = {"Content-Type": "audio/wav", "Idempotency-Key": "deploy-check"}
        a = call(
            "POST",
            f"{base}/api/pen/voice-memo",
            body=wav("mingtian_mai_niunai.wav"),
            headers=memo,
            token=token,
        )
        answer = a.as_dict()
        report.check(
            a.status == 200
            and answer.get("ok") is True
            and answer.get("text") == EXPECTED_HEARD["mingtian_mai_niunai.wav"],
            "POST /api/pen/voice-memo (one memo, the fixture's words)",
            f"{a.status} in {a.seconds:.2f} s {a.shown()}",
        )
        again = call(
            "POST",
            f"{base}/api/pen/voice-memo",
            body=wav("mingtian_mai_niunai.wav"),
            headers=memo,
            token=token,
        )
        report.check(
            again.status == 200 and again.as_dict().get("id") == answer.get("id"),
            "POST /api/pen/voice-memo again, same Idempotency-Key (no second memo)",
            f"{again.status}, the same memo",
        )
        # The rows the pen's sync already posted, as the pen posts them: every one known.
        rows = []
        for line in (
            (ROOT / "shared" / "data" / "lookups.jsonl").read_text(encoding="utf-8").splitlines()
        ):
            if line.strip():
                record = json.loads(line)
                _, pen_id, at = record["id"].split(":", 2)
                rows.append(
                    {"pen_id": int(pen_id), "at": at, "display": record["text"], "result": None}
                )
        a = json_call("POST", f"{base}/api/pen/lookups", {"lookups": rows}, token=token)
        report.check(
            a.status == 200 and a.as_dict() == {"added": 0, "known": len(rows), "skipped": 0},
            f"POST /api/pen/lookups with the {len(rows)} rows the pen already posted",
            f"{a.status} {a.shown()}",
        )

    a = call("GET", f"{base}/api/pen/capture/wait", token=token, timeout=75)
    report.check(
        a.status == 204 and 25 <= a.seconds <= 40,
        "GET /api/pen/capture/wait with no capture waiting",
        f"{a.status} after {a.seconds:.1f} s (held for capture_wait_s, 30)",
    )


def gateway(report: Report) -> None:
    report.say()
    report.say("The stock app's gateway")
    ca = CERTS / "revival_root_ca.pem"
    a = call("GET", "http://127.0.0.1/tr/wifi/test.do", headers={"Host": "test01.iot.sogou.com"})
    report.check(
        a.status == 204,
        "GET /tr/wifi/test.do (the pen's internet probe)",
        f"{a.status} {len(a.body)} bytes",
    )
    a = call("GET", "http://127.0.0.1:8780/health")
    health = a.as_dict()
    report.check(
        a.status == 200 and health.get("ok") is True,
        "GET :8780/health",
        f"{a.status} {json.dumps(health, ensure_ascii=False)[:240]}",
    )
    a = json_call(
        "POST",
        "http://127.0.0.1/api/little/timo/qa",
        {"query_text": "为什么彩虹有七种颜色"},
        headers={"Host": "tr.teemo.cn"},
    )
    answer = a.as_dict()
    text = str((answer.get("data") or {}).get("answer", {}).get("answer_text", ""))
    report.check(
        a.status == 200
        and answer.get("code") == 200
        and not failed(text)
        and len(text) <= ANSWER_MAX_CHARS,
        "POST /api/little/timo/qa (问百科)",
        f"{a.status} in {a.seconds:.2f} s, {len(text)} characters: {text}",
    )
    report.check(
        a.seconds < 30,
        "POST /api/little/timo/qa under the 30 s a child waits",
        f"{a.seconds:.2f} s",
    )
    for spoken, source, target in SENTENCES:
        config = {"source_language_code": source, "target_language_code": target}
        a = json_call(
            "POST",
            f"https://{GATEWAY}/apis/mt/v1/translate_text",
            {"text": spoken, "config": config},
            ca=ca,
        )
        out = str(a.as_dict().get("translated_text", ""))
        report.check(
            a.status == 200 and not failed(out) and out != spoken,
            f"POST /apis/mt/v1/translate_text {source[:2]}->{target[:2]} (对话翻译, over TLS)",
            f"{a.status} in {a.seconds:.2f} s {a.shown()}",
        )
    for language, line in SPOKEN.items():
        config = {
            "audio_config": {"speaking_rate": 1.0},
            "voice_config": {"language_code": language, "speaker": "female"},
        }
        a = json_call(
            "POST",
            f"https://{GATEWAY}/apis/tts/v1/synthesize",
            {"input": {"text": line}, "config": config},
            ca=ca,
        )
        mp3 = len(a.body) > 1000 and a.body[:1] == b"\xff" and a.body[1] & 0xE0 == 0xE0
        kind = a.headers.get("content-type", "")
        report.check(
            a.status == 200 and mp3,
            f"POST /apis/tts/v1/synthesize {language}, female",
            f"{a.status} in {a.seconds:.2f} s, {len(a.body)} bytes, {kind}, "
            f"starts {a.body[:3].hex()}",
        )


def certificates(report: Report) -> None:
    report.say()
    report.say("The certificate set, and what the gateway serves")
    root, leaf = CERTS / "revival_root_ca.pem", CERTS / "server_cert.pem"
    x509 = ("x509", "-in", str(root), "-noout")
    report.say(f"root CA: {openssl(*x509, '-subject', '-enddate').strip()}")
    fingerprint = openssl(*x509, "-fingerprint", "-sha256").strip().split("=")[1]
    report.say(f"its sha256 fingerprint: {fingerprint}")
    root_hash = hashlib.sha256(root.read_bytes()).hexdigest()
    for name in ("582ee95a.0", "a3f2b6ce.0"):
        same = hashlib.sha256((CERTS / name).read_bytes()).hexdigest() == root_hash
        report.check(
            same,
            f"{name}, what the pen was given",
            "the root CA, byte for byte" if same else "differs from the root CA",
        )
    on_disk = hashlib.sha256(ssl.PEM_cert_to_DER_cert(leaf.read_text())).hexdigest()
    served = ""
    try:
        context = ssl.create_default_context(cafile=str(root))
        raw = socket.create_connection(("127.0.0.1", 443), timeout=10)
        with context.wrap_socket(raw, server_hostname=GATEWAY) as tls:
            served = hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()
        report.check(
            True,
            f"the certificate on :443 for {GATEWAY}",
            f"verifies against the root CA, leaf sha256 {served[:16]}",
        )
    except (ssl.SSLError, OSError) as error:
        report.check(False, f"the certificate on :443 for {GATEWAY}", f"does not verify: {error}")
    report.check(
        served == on_disk and bool(served),
        "the leaf the gateway serves is the one on disk",
        f"on disk sha256 {on_disk[:16]}",
    )


def parent_backend(report: Report, base: str, token: str) -> None:
    report.say()
    report.say("The owner's backend, through the token's door")
    for path in ("/api/words", "/api/history", "/api/memos", "/api/readaloud"):
        a = call("GET", f"{base}{path}", token=token)
        rows = max((len(v) for v in a.as_dict().values() if isinstance(v, list)), default=0)
        report.check(
            a.status == 200 and bool(a.as_dict()),
            f"GET {path}",
            f"{a.status}, {rows} rows, {len(a.body)} bytes",
        )
    for path in ("/api/words", "/api/history"):
        a = call("GET", f"{base}{path}?q=ove&limit=5", token=token)
        found = a.as_dict().get("total")
        # The rows are the child's: the count is the evidence, not the words.
        report.check(
            a.status == 200 and isinstance(found, int),
            f"GET {path}?q=ove",
            f"{a.status}, total {found}",
        )
    for kind in ("words", "history", "memos"):
        a = call("GET", f"{base}/api/{kind}/export.csv", token=token)
        report.check(
            a.status == 200 and "text/csv" in a.headers.get("content-type", ""),
            f"GET /api/{kind}/export.csv",
            f"{a.status}, {len(a.body)} bytes, {a.headers.get('content-type', '')}",
        )
        a = call("GET", f"{base}/api/{kind}/export.xlsx", token=token)
        good = a.status == 200 and a.body[:2] == b"PK" and a.headers.get("content-type") == XLSX
        report.check(
            good,
            f"GET /api/{kind}/export.xlsx",
            f"{a.status}, {len(a.body)} bytes, {a.headers.get('content-type', '')}, {a.body[:2]!r}",
        )
    a = call("GET", f"{base}/api/words/export.csv", ua=BROWSER)
    report.check(
        a.status == 303 and a.headers.get("location") == "/",
        "GET /api/words/export.csv from a browser without a session",
        f"{a.status} -> {a.headers.get('location', '')}",
    )


def port_taken() -> bool:
    listening = subprocess.run(
        ["lsof", "-nP", "-iTCP:8795", "-sTCP:LISTEN"], capture_output=True
    ).stdout
    return bool(listening.strip())


def log_tail(report: Report, log: Path) -> None:
    report.say("its log, the last lines:")
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines()[-6:]:
        report.say(f"  {line[:200]}")


@contextlib.contextmanager
def second_instance(release: Path, env: dict[str, str], overrides: dict[str, str], work: str):
    """The release once more on the fallback ports, over the hub's own data
    directory and settings, with `overrides` on top. Yields the process, its
    log, the base URL and the seconds it took to answer; it is stopped with
    SIGTERM on the way out, whatever happened in between."""
    log = Path(work) / "hub.log"
    with log.open("wb") as sink:
        hub = subprocess.Popen(
            [str(release / ".venv" / "bin" / "python"), "-m", "pen_hub"],
            cwd=ROOT / "shared",
            env={**os.environ, **env, **FALLBACK_PORTS, **overrides},
            stdout=sink,
            stderr=subprocess.STDOUT,
        )
    try:
        base = f"http://127.0.0.1:{FALLBACK_PORTS['PEN_HUB_HTTP_PORT']}"
        n = 0
        while n < 60:
            try:
                if call("GET", f"{base}/healthz", timeout=2).body:
                    break
            except OSError:
                pass
            time.sleep(1)
            n += 1
        yield hub, log, base, n
    finally:
        hub.send_signal(signal.SIGTERM)
        try:
            hub.wait(timeout=20)
        except subprocess.TimeoutExpired:
            hub.kill()
            hub.wait()


def pages(report: Report, env: dict[str, str], release: Path) -> None:
    """The owner's five pages and their exports, read as a browser reads them: on
    a second instance of the release that differs from the hub in its ports and
    in holding a passphrase made here. The owner's own passphrase is not used."""
    report.say()
    report.say(
        "The owner's pages: a second instance of the release, "
        "signed into with a passphrase made here"
    )
    if port_taken():
        report.check(False, "the port of the second instance", "8795 is taken; nothing was started")
        return
    secret = secrets.token_urlsafe(24)
    made = subprocess.run(
        [
            str(release / ".venv" / "bin" / "python"),
            "-c",
            "import sys; from pen_hub.owner import hash_passphrase; "
            "print(hash_passphrase(sys.stdin.readline()))",
        ],
        input=secret,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    report.forbidden += [secret, made]
    with tempfile.TemporaryDirectory(prefix="pen-hub-pages-") as work:
        with second_instance(release, env, {"PEN_HUB_OWNER_PASSWORD_HASH": made}, work) as (
            hub,
            log,
            base,
            n,
        ):
            report.note("the second instance", f"up after {n} s, on {base}, same data directory")
            a = call(
                "POST",
                f"{base}/login",
                body=f"passphrase={urllib.parse.quote(secret, safe='')}&next=".encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                ua=BROWSER,
            )
            baked = a.headers.get("set-cookie", "")
            cookie = baked.split(";")[0]
            report.forbidden.append(cookie.partition("=")[2])
            where = a.headers.get("location", "")
            marks = "httponly" in baked.lower() and "samesite=strict" in baked.lower()
            report.check(
                a.status == 303 and cookie.startswith("pen_hub_owner=") and where == "/words",
                "POST /login with the passphrase made here",
                f"{a.status} -> {where}; cookie HttpOnly and SameSite=Strict: "
                f"{'yes' if marks else 'no'}",
            )
            signed = {"Cookie": cookie}
            for page in ("/words", "/history", "/memos", "/readaloud", "/status"):
                a = call("GET", f"{base}{page}", headers=signed, ua=BROWSER)
                html = a.body.decode("utf-8", "replace")
                title = re.search(r"<title>(.*?)</title>", html)
                name = title.group(1) if title else "?"
                rows = html.split("<tbody>", 1)[1].count("<tr") if "<tbody>" in html else 0
                report.check(
                    a.status == 200 and "text/html" in a.headers.get("content-type", ""),
                    f"GET {page} signed in",
                    f"{a.status}, {len(a.body)} bytes, title {name!r}, {rows} rows",
                )
            for kind in ("words", "history", "memos"):
                for form in ("csv", "xlsx"):
                    a = call("GET", f"{base}/api/{kind}/export.{form}", headers=signed, ua=BROWSER)
                    report.check(
                        a.status == 200,
                        f"GET /api/{kind}/export.{form} as a page's link does, signed in",
                        f"{a.status}, {len(a.body)} bytes",
                    )
            a = call("POST", f"{base}/logout", headers=signed, ua=BROWSER)
            report.check(
                a.status == 303 and a.headers.get("location") == "/",
                "POST /logout",
                f"{a.status} -> {a.headers.get('location', '')}",
            )
            a = call("GET", f"{base}/words", headers=signed, ua=BROWSER)
            gone = a.headers.get("location", "")
            report.check(
                a.status == 303 and gone == "/?next=/words",
                "GET /words with the cookie of the session that ended",
                f"{a.status} -> {gone}",
            )
        report.note("the second instance", f"stopped with SIGTERM, exit {hub.returncode}")
        log_tail(report, log)


def fallback(report: Report, env: dict[str, str], release: Path) -> None:
    """A second instance of the release on other ports, with Hermes out of reach."""
    report.say()
    report.say(
        "The fallback brain: a second instance of the release, Hermes pointed at a closed port"
    )
    if port_taken():
        report.check(False, "the port of the second instance", "8795 is taken; nothing was started")
        return
    enabled = (
        env.get("PEN_HUB_FALLBACK_BASE_URL", "").strip()
        and env.get("PEN_HUB_FALLBACK_API_KEY", "").strip()
    )
    report.note(
        "the fallback in the environment file",
        "enabled, base URL and key both set" if enabled else "NOT enabled: a name is empty",
    )
    if not enabled:
        report.check(
            False, "POST /api/pen/ask with Hermes out of reach", "the fallback is not configured"
        )
        return
    out_of_reach = {"PEN_HUB_HERMES_BASE_URL": DEAD_HERMES}
    with tempfile.TemporaryDirectory(prefix="pen-hub-fallback-") as work:
        with second_instance(release, env, out_of_reach, work) as (hub, log, base, n):
            a = call("GET", f"{base}/healthz")
            health = a.body.decode("utf-8", "replace")
            report.check(
                a.body == b'{"hermes": "down"}',
                "GET /healthz of the second instance",
                f"{a.status} {health}, up after {n} s",
            )
            a = json_call(
                "POST",
                f"{base}/api/pen/ask",
                {"text": "恐龙为什么会灭绝？"},
                token=env["PEN_HUB_API_TOKEN"],
            )
            answer = a.as_dict()
            text = answer.get("text", "")
            report.check(
                a.status == 200
                and answer.get("ok") is True
                and not failed(text)
                and len(text) <= ANSWER_MAX_CHARS,
                "POST /api/pen/ask with Hermes out of reach",
                f"{a.status} in {a.seconds:.2f} s, {len(text)} characters: {text}",
            )
            report.check(
                a.seconds < 12,
                "answered by the fallback within 12 s",
                f"{a.seconds:.2f} s (fallback_after_s)",
            )
        report.note("the second instance", f"stopped with SIGTERM, exit {hub.returncode}")
        log_tail(report, log)


def main() -> int:
    parser = argparse.ArgumentParser(description="the live checks of a deploy")
    parser.add_argument("--base", default="http://127.0.0.1:8790", help="the hub's HTTP door")
    parser.add_argument(
        "--release", default=str(ROOT / "current"), help="a release directory, for --fallback"
    )
    parser.add_argument("--no-write", action="store_true", help="file no memo, post no lookups")
    parser.add_argument(
        "--fallback", action="store_true", help="start a second instance with Hermes out of reach"
    )
    parser.add_argument(
        "--pages",
        action="store_true",
        help="a second instance signed into with a passphrase made here reads the owner's pages",
    )
    parser.add_argument(
        "--only",
        default="",
        help="a comma-separated subset of door,pen,gateway,certs,backend; none for no part",
    )
    args = parser.parse_args()
    env = shell_env(ENV_FILE)
    token = env["PEN_HUB_API_TOKEN"]
    release = Path(args.release).resolve()
    report = Report()
    parts: dict[str, Callable[[], None]] = {
        "door": lambda: hub_door(report, args.base, token),
        "pen": lambda: pen_routes(report, args.base, token, not args.no_write),
        "gateway": lambda: gateway(report),
        "certs": lambda: certificates(report),
        "backend": lambda: parent_backend(report, args.base, token),
    }
    wanted = [] if args.only == "none" else args.only.split(",") if args.only else list(parts)
    unknown = [part for part in wanted if part not in parts]
    if unknown:
        parser.error(f"--only knows {', '.join(parts)} and none, not {', '.join(unknown)}")
    report.say(
        f"deploy/203/checks.py on {socket.gethostname()} at {time.strftime('%Y-%m-%d %H:%M:%S')}"
    )
    how = f"hub {args.base}; release {release.name}; checks {', '.join(wanted) or 'none'}"
    report.say(
        how
        + (" + fallback" if args.fallback else "")
        + (" + pages" if args.pages else "")
        + (" (--no-write)" if args.no_write else "")
    )
    started = time.perf_counter()
    if args.fallback:
        fallback(report, env, release)
    if args.pages:
        pages(report, env, release)
    for part in wanted:
        parts[part]()
    report.say()
    report.say(f"{report.ok} ok, {report.failed} failed, in {time.perf_counter() - started:.0f} s")
    # The output goes into the repository's evidence: no key, token or hash may be
    # in it, nor the passphrase made for a moment and what was made of it.
    text = "\n".join(report.lines)
    held = {name: value for name, value in env.items() if any(m in name for m in SECRET_MARKS)}
    leaked = sorted(name for name, value in held.items() if len(value) >= 8 and value in text)
    if any(len(value) >= 8 and value in text for value in report.forbidden):
        leaked.append("the passphrase made for a moment")
    if leaked:
        print(f"NOT EVIDENCE: the output holds the value of {', '.join(leaked)}", file=sys.stderr)
        return 2
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
