"""deploy/203/checks.py — what the pen, the stock app and a parent ask of the hub
and the gateway, each asked once, with the answer printed.

    deploy/203/checks.py                  the hub and the gateway as they serve: the token from
                                         ~/pen-hub/shared/env, http://127.0.0.1:8790, 80 and 443
    deploy/203/checks.py --rehearse --env FILE --release DIR
                                         the release once more on this machine, alone, with FILE:
                                         everything below, on instances for the moment

On the hub and the gateway as they serve, nothing is filed and the brain is
asked nothing, unless `--write` is given: a memo would stay in the child's
list, and a question would stay in the pen's conversation with Hermes.

`--rehearse` starts the release's hub and its gateway on ports of their own,
bound to 127.0.0.1 alone, out of home directories of their own laid out as
~/pen-hub/shared is (the hub's hold a copy of the hub's records, the gateway's
a copy of the certificate set, for the gateway finds it by a path relative to
where it works), reading the model where it lies, in a Hermes conversation of
their own. The hub and the gateway as they serve are asked nothing. There
everything is asked: the door; the pen's routes, the memo and the lookups
included; the gateway's 问百科, 对话翻译 and speech over TLS; the owner's five
pages behind a passphrase made for the moment; and the fallback brain with
Hermes out of reach, first on a closed port (it fails at once) and then on one
that takes the connection and never answers (it stalls past
`fallback_after_s`). The fallback is proven by an answer that came and by what
the instance logged, not by /healthz, whose field is `ok` when Hermes or the
fallback is reachable.

Every line is `[ok]`, `[FAIL]` or `[note]`, with the status, the seconds and the
answer. No key, token or hash of the environment file is printed, nor the
passphrase made for the moment and what was made of it: each is replaced by its
name on the way out, and the exit status is 2 if one were left. The exit status
is 0 when no line is `[FAIL]`. An instance that does not come up is said so and
is stopped all the same.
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
import shutil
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
MODEL = ROOT / "shared" / "models" / "sensevoice"
CERTS = ROOT / "shared" / "data" / "revival-certs"
RECORDS = ("lookups.jsonl", "memos.jsonl", "readaloud.jsonl")
FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
FRAME_BYTES = 640 * 480 * 3 // 2
BROWSER = "Mozilla/5.0 (the check of a deploy)"
PROGRAM = "pen-hub-deploy-check"
GATEWAY = "api.zhiyin.sogou.com"
TEEMO = "tr.teemo.cn"
OCTET = {"Content-Type": "application/octet-stream"}
WAV = {"Content-Type": "audio/wav"}
FORM = {"Content-Type": "application/x-www-form-urlencoded"}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ANSWER_MAX_CHARS = 200
EXPECTED_HEARD = {
    "shiji_dian.wav": "现在几点",
    "mingtian_mai_niunai.wav": "明天买牛奶",
    "konglong_weishenme_miejue.wav": "恐龙为什么会灭绝",
}
QUESTION = "恐龙为什么会灭绝？"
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
FAILURE_MARKS = ("家里的大脑", "The brain at home", "家の脳が今", "Le cerveau de la maison")
SECRET_MARKS = ("KEY", "TOKEN", "PASSWORD", "SECRET", "HASH")
# The ports of an instance for the moment: the hub's three, the gateway's four.
HUB_PORTS = {
    "PEN_HUB_HTTP_PORT": "8795",
    "PEN_HUB_TCP_PORT": "8768",
    "PEN_HUB_DISCOVERY_UDP_PORT": "8769",
}
GATEWAY_PORTS = {
    "PEN_HUB_REVIVAL_HTTP_PORT": "18080",
    "PEN_HUB_REVIVAL_HTTPS_PORT": "18443",
    "PEN_HUB_REVIVAL_COMPANION_HTTP_PORT": "18780",
    "PEN_HUB_REVIVAL_COMPANION_HTTPS_PORT": "18783",
}
HUB_ALONE = "http://127.0.0.1:8795"
GATEWAY_ALONE = "http://127.0.0.1:18080"
DEAD = 9  # a port on this machine that nothing listens on
FALLBACK_AFTER_S = 12.0
TURN_BUDGET_S = 28.0
TOOK_OVER = "the primary brain did not answer"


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

    def took(self) -> str:
        """`200 in 1.23 s`: what most lines start with."""
        return f"{self.status} in {self.seconds:.2f} s"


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


def read_of(text: str) -> bool:
    """Whether a reading of the sample frame is its whole line, spaces aside."""
    squeezed = "".join(text.split())
    return "小猫在花园里追蝴蝶。" in squeezed and "Thequickbrownfox" in squeezed


def answered(a: Answer) -> tuple[bool, str]:
    """Whether `/api/pen/ask` answered with something to say, and that text."""
    text = a.as_dict().get("text", "")
    good = a.status == 200 and a.as_dict().get("ok") is True and not failed(text)
    return good and len(text) <= ANSWER_MAX_CHARS, text


class Report:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.failed = 0
        self.ok = 0
        self.secrets: dict[str, str] = {}  # a value, to the name it goes out as

    def hush(self, name: str, value: str) -> None:
        if len(value) >= 8:
            self.secrets[value] = f"<{name}>"

    def clean(self, text: str) -> str:
        for value, name in self.secrets.items():
            text = text.replace(value, name)
        return text

    def say(self, text: str = "") -> None:
        for line in text.splitlines() or [""]:
            line = self.clean(line)
            self.lines.append(line)
            print(line, flush=True)

    def check(self, passed: bool, what: str, detail: str) -> None:
        self.ok += bool(passed)
        self.failed += not passed
        self.say(f"[{'ok' if passed else 'FAIL'}] {what}: {detail}")

    def note(self, what: str, detail: str) -> None:
        self.say(f"[note] {what}: {detail}")


def shell_env(path: Path) -> dict[str, str]:
    """The settings an environment file defines, as run-service.sh reads them:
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
    report.check(a.status == 200 and health == '{"hermes": "ok"}', "GET /healthz", health)
    a = call("GET", f"{base}/api/status", token=token)
    report.check(a.status == 200 and "pen_connected" in a.as_dict(), "GET /api/status", a.shown())
    a = call("GET", f"{base}/api/status")
    report.check(a.status == 401, "GET /api/status without the token", a.shown(60))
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
        headers=FORM,
        ua=BROWSER,
    )
    form = "password" in a.body.decode("utf-8", "replace").lower()
    # tests/e2e/test_backend_door.py: a wrong passphrase is the form again, with 401.
    report.check(
        a.status == 401 and form,
        "POST /login with a wrong passphrase (the form again, 401)",
        f"{a.status}, {len(a.body)} bytes",
    )


def pen_routes(report: Report, base: str, token: str, write: bool, data: Path) -> None:
    """The routes the pen's pages use. Without `write` nothing is filed and the
    brain is asked nothing: what is left is heard and read on this machine."""
    report.say()
    if write:
        report.say("The pen's routes")
    else:
        report.say("The pen's routes, smoke: heard and read here, nothing asked, nothing filed")
    frame = zlib.decompress((FIXTURES / "camera" / "one_line_zh_en.nv12.zlib").read_bytes())
    a = call("POST", f"{base}/api/pen/read-photo", body=frame, headers=OCTET, token=token)
    text = a.as_dict().get("text", "")
    whole = len(frame) == FRAME_BYTES and a.as_dict().get("ok") is True and read_of(text)
    report.check(
        whole, f"POST /api/pen/read-photo ({len(frame)} bytes of NV12)", f"{a.took()} {a.shown()}"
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
            f"{a.took()} {a.shown()}",
        )

    if not write:
        report.note(
            "POST /api/pen/ask, voice-ask, translate, voice-translate, voice-memo, lookups",
            "not asked (--write was not given)",
        )
    else:
        a = json_call("POST", f"{base}/api/pen/ask", {"text": QUESTION}, token=token)
        good, text = answered(a)
        report.check(good, "POST /api/pen/ask", f"{a.took()}, {len(text)} characters: {text}")
        report.check(
            a.seconds < 30, "POST /api/pen/ask under the 30 s a child waits", f"{a.seconds:.2f} s"
        )

        clip = wav("konglong_weishenme_miejue.wav")
        a = call("POST", f"{base}/api/pen/voice-ask", body=clip, headers=WAV, token=token)
        good, text = answered(a)
        question = a.as_dict().get("question", "")
        good = good and question == EXPECTED_HEARD["konglong_weishenme_miejue.wav"]
        report.check(
            good,
            "POST /api/pen/voice-ask",
            f"{a.took()}, heard {question!r}, {len(text)} characters: {a.shown()}",
        )

        for spoken, source, target in SENTENCES:
            body = {"text": spoken, "source": source[:2], "target": target[:2]}
            a = json_call("POST", f"{base}/api/pen/translate", body, token=token)
            out = a.as_dict().get("text", "")
            good = a.status == 200 and a.as_dict().get("ok") is True and not failed(out)
            report.check(
                good and out != spoken,
                f"POST /api/pen/translate {source[:2]}->{target[:2]}",
                f"{a.took()} {a.shown()}",
            )

        clip = wav("mingtian_mai_niunai.wav")
        a = call(
            "POST",
            f"{base}/api/pen/voice-translate?source=zh&target=en",
            body=clip,
            headers=WAV,
            token=token,
        )
        out = a.as_dict().get("text", "")
        heard = a.as_dict().get("heard", "")
        good = a.status == 200 and a.as_dict().get("ok") is True and not failed(out)
        good = good and heard == EXPECTED_HEARD["mingtian_mai_niunai.wav"]
        report.check(
            good, "POST /api/pen/voice-translate?source=zh&target=en", f"{a.took()} {a.shown()}"
        )

        memo = {"Content-Type": "audio/wav", "Idempotency-Key": "deploy-check"}
        a = call("POST", f"{base}/api/pen/voice-memo", body=clip, headers=memo, token=token)
        good = a.status == 200 and a.as_dict().get("ok") is True
        good = good and a.as_dict().get("text") == EXPECTED_HEARD["mingtian_mai_niunai.wav"]
        report.check(
            good,
            "POST /api/pen/voice-memo (one memo, the fixture's words)",
            f"{a.took()} {a.shown()}",
        )
        again = call("POST", f"{base}/api/pen/voice-memo", body=clip, headers=memo, token=token)
        same = again.status == 200 and again.as_dict().get("id") == a.as_dict().get("id")
        report.check(
            same,
            "POST /api/pen/voice-memo again, same Idempotency-Key (no second memo)",
            f"{again.status}, the same memo",
        )
        # The rows the pen's sync already posted, as the pen posts them: every one known.
        rows = []
        for line in (data / "lookups.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                _, pen_id, at = record["id"].split(":", 2)
                rows.append(
                    {"pen_id": int(pen_id), "at": at, "display": record["text"], "result": None}
                )
        a = json_call("POST", f"{base}/api/pen/lookups", {"lookups": rows}, token=token)
        known = a.status == 200 and a.as_dict() == {"added": 0, "known": len(rows), "skipped": 0}
        report.check(
            known,
            f"POST /api/pen/lookups with the {len(rows)} rows the pen already posted",
            f"{a.status} {a.shown()}",
        )

    a = call("GET", f"{base}/api/pen/capture/wait", token=token, timeout=75)
    held = a.status == 204 and 25 <= a.seconds <= 40
    report.check(
        held,
        "GET /api/pen/capture/wait with no capture waiting",
        f"{a.status} after {a.seconds:.1f} s (held for capture_wait_s, 30)",
    )


def gateway(report: Report, http: str, https: str, ca: Path, ask: bool) -> None:
    """The stock app's cloud: `http` is where tr.teemo.cn comes, `https` where
    api.zhiyin.sogou.com comes. Without `ask` the brain is asked nothing."""
    report.say()
    if ask:
        report.say("The stock app's gateway")
    else:
        report.say("The stock app's gateway, smoke: nothing asked of the brain")
    a = call("GET", f"{http}/tr/wifi/test.do", headers={"Host": "test01.iot.sogou.com"})
    report.check(
        a.status == 204,
        "GET /tr/wifi/test.do (the pen's internet probe)",
        f"{a.status} {len(a.body)} bytes",
    )
    a = call("GET", f"{http}/health")
    health = a.as_dict()
    shown = json.dumps(health, ensure_ascii=False)[:240]
    report.check(a.status == 200 and health.get("ok") is True, "GET /health", f"{a.status} {shown}")
    if ask:
        a = json_call(
            "POST",
            f"{http}/api/little/timo/qa",
            {"query_text": "为什么彩虹有七种颜色"},
            headers={"Host": TEEMO},
        )
        text = str((a.as_dict().get("data") or {}).get("answer", {}).get("answer_text", ""))
        good = a.status == 200 and a.as_dict().get("code") == 200 and not failed(text)
        report.check(
            good and len(text) <= ANSWER_MAX_CHARS,
            "POST /api/little/timo/qa (问百科)",
            f"{a.took()}, {len(text)} characters: {text}",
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
                f"{https}/apis/mt/v1/translate_text",
                {"text": spoken, "config": config},
                ca=ca,
            )
            out = str(a.as_dict().get("translated_text", ""))
            good = a.status == 200 and not failed(out) and out != spoken
            report.check(
                good,
                f"POST /apis/mt/v1/translate_text {source[:2]}->{target[:2]} (对话翻译, over TLS)",
                f"{a.took()} {a.shown()}",
            )
    else:
        report.note(
            "POST /api/little/timo/qa and /apis/mt/v1/translate_text",
            "not asked (--write was not given)",
        )
    for language, line in SPOKEN.items():
        voice = {"language_code": language, "speaker": "female"}
        config = {"audio_config": {"speaking_rate": 1.0}, "voice_config": voice}
        a = json_call(
            "POST",
            f"{https}/apis/tts/v1/synthesize",
            {"input": {"text": line}, "config": config},
            ca=ca,
        )
        mp3 = len(a.body) > 1000 and a.body[:1] == b"\xff" and a.body[1] & 0xE0 == 0xE0
        kind = a.headers.get("content-type", "")
        report.check(
            a.status == 200 and mp3,
            f"POST /apis/tts/v1/synthesize {language}, female",
            f"{a.took()}, {len(a.body)} bytes, {kind}, starts {a.body[:3].hex()}",
        )


def certificates(report: Report, certs: Path, https_port: int) -> None:
    """The set in `certs`, and what the gateway serves for the stock app's name
    on `https_port` of this machine."""
    report.say()
    report.say("The certificate set, and what the gateway serves")
    root, leaf = certs / "revival_root_ca.pem", certs / "server_cert.pem"
    x509 = ("x509", "-in", str(root), "-noout")
    report.say(f"root CA: {openssl(*x509, '-subject', '-enddate').strip()}")
    fingerprint = openssl(*x509, "-fingerprint", "-sha256").strip().split("=")[1]
    report.say(f"its sha256 fingerprint: {fingerprint}")
    root_hash = hashlib.sha256(root.read_bytes()).hexdigest()
    for name in ("582ee95a.0", "a3f2b6ce.0"):
        same = hashlib.sha256((certs / name).read_bytes()).hexdigest() == root_hash
        report.check(
            same,
            f"{name}, what the pen was given",
            "the root CA, byte for byte" if same else "differs from the root CA",
        )
    on_disk = hashlib.sha256(ssl.PEM_cert_to_DER_cert(leaf.read_text())).hexdigest()
    served = ""
    what = f"the certificate on :{https_port} for {GATEWAY}"
    try:
        context = ssl.create_default_context(cafile=str(root))
        raw = socket.create_connection(("127.0.0.1", https_port), timeout=10)
        with context.wrap_socket(raw, server_hostname=GATEWAY) as tls:
            served = hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()
        report.check(True, what, f"verifies against the root CA, leaf sha256 {served[:16]}")
    except (ssl.SSLError, OSError) as error:
        report.check(False, what, f"does not verify: {error}")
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


def tail(report: Report, log: Path, lines: int = 6) -> None:
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]:
        report.say(f"  {line[:220]}")


def bound_by(pid: int) -> set[str]:
    """The addresses a process listens on, TCP and UDP: `host:port` each."""
    done = subprocess.run(
        ["lsof", "-nP", "-a", "-p", str(pid), "-i"], capture_output=True, text=True
    )
    found = set()
    for line in done.stdout.splitlines()[1:]:
        tokens = line.split()
        if "(LISTEN)" in tokens or "UDP" in tokens:
            found.update(t for t in tokens[-3:] if re.fullmatch(r"[\d.]+:\d+", t))
    return found


def ports_in_use(*ports: str) -> list[str]:
    """The ports of the list that something listens on, TCP or UDP."""
    asked = [f"-i:{port}" for port in ports]
    done = subprocess.run(["lsof", "-nP", *asked], capture_output=True, text=True)
    names = {line.split()[-2] for line in done.stdout.splitlines()[1:]}
    return sorted({p for p in ports if any(name.endswith(f":{p}") for name in names)})


@contextlib.contextmanager
def alone(
    report: Report,
    release: Path,
    env: dict[str, str],
    module: str,
    home: Path,
    health: str,
    ports: dict[str, str],
    **on_top: str,
):
    """The release once more: `python -m module` out of `home`, on `ports`, bound
    to 127.0.0.1 alone, with the environment file's settings and `on_top`. Yields
    (process, log, seconds, up): `up` is whether `health` answered 200 within a
    minute. What it bound is checked against the ports. Stopped with SIGTERM on
    the way out, up or not."""
    log = home / f"{module}.log"
    with log.open("wb") as sink:
        proc = subprocess.Popen(
            [str(release / ".venv" / "bin" / "python"), "-m", module],
            cwd=home,
            env={**os.environ, **env, "PEN_HUB_BIND_HOST": "127.0.0.1", **ports, **on_top},
            stdout=sink,
            stderr=subprocess.STDOUT,
        )
    try:
        started, up = time.perf_counter(), False
        while time.perf_counter() - started < 60 and proc.poll() is None:
            try:
                up = call("GET", health, timeout=2).status == 200
            except OSError:
                up = False
            if up:
                break
            time.sleep(1)
        seconds = time.perf_counter() - started
        if up:
            bound = bound_by(proc.pid)
            report.note(
                f"the {module} instance",
                f"up after {seconds:.0f} s, pid {proc.pid}; bound {' '.join(sorted(bound))}",
            )
            report.check(
                bound == {f"127.0.0.1:{port}" for port in ports.values()},
                f"ports of the {module} instance",
                "127.0.0.1 alone, and only its own",
            )
        else:
            gone = (
                f"it exited with {proc.returncode}" if proc.poll() is not None else "still running"
            )
            report.check(
                False,
                f"the {module} instance came up",
                f"no HTTP 200 from {health} in {seconds:.0f} s; {gone}",
            )
            tail(report, log)
        yield proc, log, seconds, up
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        report.note(f"the {module} instance", f"stopped, exit {proc.returncode}")


def took_over(log: Path) -> str:
    """The line in which the instance says its primary brain did not answer."""
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if TOOK_OVER in line:
            return line[:200]
    return f"no line with {TOOK_OVER!r} in the instance's log"


def fallback(report: Report, release: Path, env: dict[str, str], work: Path, **common: str) -> None:
    """The fallback brain, with Hermes out of reach two ways. A closed port makes
    Hermes fail at once; a port that takes the connection and never answers makes
    it stall, and the hub goes over at `fallback_after_s`."""
    report.say()
    report.say("The fallback brain: the release's hub with Hermes out of reach")
    enabled = bool(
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
    token = env["PEN_HUB_API_TOKEN"]
    probe = socket.socket()
    probe.settimeout(2)
    refused = probe.connect_ex(("127.0.0.1", DEAD)) != 0
    probe.close()
    report.check(
        refused, "the Hermes address of the first instance", f"127.0.0.1:{DEAD} takes no connection"
    )
    health = f"{HUB_ALONE}/healthz"
    closed = f"http://127.0.0.1:{DEAD}/v1"
    with alone(
        report,
        release,
        env,
        "pen_hub",
        work / "closed",
        health,
        HUB_PORTS,
        **common,
        PEN_HUB_HERMES_BASE_URL=closed,
    ) as (_, log, _, up):
        if up:
            state = call("GET", health).body.decode("utf-8", "replace")
            report.note(
                "GET /healthz of the instance",
                f"{state} (ok when Hermes or the fallback is reachable: not the proof)",
            )
            a = json_call("POST", f"{HUB_ALONE}/api/pen/ask", {"text": QUESTION}, token=token)
            good, text = answered(a)
            report.check(
                good,
                "POST /api/pen/ask, Hermes on a closed port",
                f"{a.took()}, {len(text)} characters: {text}",
            )
            report.check(
                a.seconds < FALLBACK_AFTER_S,
                "answered without waiting for fallback_after_s",
                f"{a.seconds:.2f} s (it failed at once; the wait would be {FALLBACK_AFTER_S:.0f})",
            )
            report.check(
                TOOK_OVER in log.read_text(encoding="utf-8", errors="replace"),
                "the instance's log says the primary did not answer",
                took_over(log),
            )
    with black_hole() as port:
        stalled = f"http://127.0.0.1:{port}/v1"
        with alone(
            report,
            release,
            env,
            "pen_hub",
            work / "stall",
            health,
            HUB_PORTS,
            **common,
            PEN_HUB_HERMES_BASE_URL=stalled,
        ) as (_, log, _, up):
            if up:
                a = json_call("POST", f"{HUB_ALONE}/api/pen/ask", {"text": QUESTION}, token=token)
                good, text = answered(a)
                what = "POST /api/pen/ask, Hermes taking the connection and never answering"
                report.check(good, what, f"{a.took()}, {len(text)} characters: {text}")
                held = FALLBACK_AFTER_S <= a.seconds < TURN_BUDGET_S
                report.check(
                    held,
                    "answered after the stall, within the turn's budget",
                    f"{a.seconds:.2f} s (fallback_after_s {FALLBACK_AFTER_S:.0f}, "
                    f"turn_budget_s {TURN_BUDGET_S:.0f})",
                )
                report.check(
                    TOOK_OVER in log.read_text(encoding="utf-8", errors="replace"),
                    "the instance's log says the primary did not answer",
                    took_over(log),
                )


@contextlib.contextmanager
def black_hole():
    """A port on 127.0.0.1 that takes a connection and never answers."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(16)
    try:
        yield server.getsockname()[1]
    finally:
        server.close()


def pages(report: Report, release: Path, env: dict[str, str], home: Path, **common: str) -> None:
    """The owner's five pages and their exports, read as a browser reads them: on
    an instance that differs from the hub in its ports and in holding a
    passphrase made here. The owner's own passphrase is not used."""
    report.say()
    report.say(
        "The owner's pages: an instance of the release, signed into with a passphrase made here"
    )
    secret = secrets.token_urlsafe(24)
    hashed = (
        "import sys; from pen_hub.owner import hash_passphrase; "
        "print(hash_passphrase(sys.stdin.readline()))"
    )
    python = str(release / ".venv" / "bin" / "python")
    made = subprocess.run(
        [python, "-c", hashed], input=secret, capture_output=True, text=True, check=True
    ).stdout.strip()
    report.hush("passphrase made for the moment", secret)
    report.hush("its hash", made)
    health = f"{HUB_ALONE}/healthz"
    with alone(
        report,
        release,
        env,
        "pen_hub",
        home,
        health,
        HUB_PORTS,
        **common,
        PEN_HUB_OWNER_PASSWORD_HASH=made,
    ) as (_, _, _, up):
        if not up:
            return
        form = f"passphrase={urllib.parse.quote(secret, safe='')}&next=".encode()
        a = call("POST", f"{HUB_ALONE}/login", body=form, headers=FORM, ua=BROWSER)
        baked = a.headers.get("set-cookie", "")
        cookie = baked.split(";")[0]
        report.hush("the cookie of the moment", cookie.partition("=")[2])
        where = a.headers.get("location", "")
        marks = "httponly" in baked.lower() and "samesite=strict" in baked.lower()
        good = a.status == 303 and cookie.startswith("pen_hub_owner=") and where == "/words"
        report.check(
            good,
            "POST /login with the passphrase made here",
            f"{a.status} -> {where}; cookie HttpOnly and SameSite=Strict: "
            f"{'yes' if marks else 'no'}",
        )
        signed = {"Cookie": cookie}
        for page in ("/words", "/history", "/memos", "/readaloud", "/status"):
            a = call("GET", f"{HUB_ALONE}{page}", headers=signed, ua=BROWSER)
            html = a.body.decode("utf-8", "replace")
            title = re.search(r"<title>(.*?)</title>", html)
            rows = html.split("<tbody>", 1)[1].count("<tr") if "<tbody>" in html else 0
            good = a.status == 200 and "text/html" in a.headers.get("content-type", "")
            report.check(
                good,
                f"GET {page} signed in",
                f"{a.status}, {len(a.body)} bytes, title {title.group(1) if title else '?'!r}, "
                f"{rows} rows",
            )
        for kind in ("words", "history", "memos"):
            for form in ("csv", "xlsx"):
                a = call("GET", f"{HUB_ALONE}/api/{kind}/export.{form}", headers=signed, ua=BROWSER)
                report.check(
                    a.status == 200,
                    f"GET /api/{kind}/export.{form} as a page's link does, signed in",
                    f"{a.status}, {len(a.body)} bytes",
                )
        a = call("POST", f"{HUB_ALONE}/logout", headers=signed, ua=BROWSER)
        report.check(
            a.status == 303 and a.headers.get("location") == "/",
            "POST /logout",
            f"{a.status} -> {a.headers.get('location', '')}",
        )
        a = call("GET", f"{HUB_ALONE}/words", headers=signed, ua=BROWSER)
        gone = a.headers.get("location", "")
        report.check(
            a.status == 303 and gone == "/?next=/words",
            "GET /words with the cookie of the session that ended",
            f"{a.status} -> {gone}",
        )


def rehearse(report: Report, env: dict[str, str], release: Path, token: str) -> None:
    """Everything on instances of `release` for the moment, with `env`."""
    report.say()
    report.say(f"THE REHEARSAL: {release.name} once more on this machine, alone")
    mine = (*HUB_PORTS.values(), *GATEWAY_PORTS.values())
    taken = ports_in_use(*mine)
    report.check(
        not taken,
        f"the ports of the instances ({', '.join(mine)})",
        f"in use: {' '.join(taken)}; nothing was started" if taken else "none of them in use",
    )
    if taken:
        return
    session = {"PEN_HUB_HERMES_SESSION_ID": f"pen-hub:deploy-check-{time.strftime('%Y%m%d%H%M%S')}"}
    hub_health = f"{HUB_ALONE}/healthz"
    with tempfile.TemporaryDirectory(prefix="pen-hub-rehearsal-") as scratch:
        work = Path(scratch)
        homes = {name: work / name for name in ("hub", "gateway", "closed", "stall", "pages")}
        for home in homes.values():
            home.mkdir()
        for home in (homes["hub"], homes["pages"]):
            (home / "data").mkdir()
            for name in (
                RECORDS
            ):  # a copy of the hub's records: the pages have rows, and what is filed lands here
                if (ROOT / "shared" / "data" / name).exists():
                    shutil.copy2(ROOT / "shared" / "data" / name, home / "data" / name)
        certs = homes["gateway"] / "data" / "revival-certs"
        shutil.copytree(CERTS, certs)  # the gateway finds the set by data/revival-certs, of its own
        common = {"PEN_HUB_ASR_MODEL_DIR": str(MODEL), **session}
        with alone(
            report, release, env, "pen_hub", homes["hub"], hub_health, HUB_PORTS, **common
        ) as (_, log, _, up):
            if up:
                hub_door(report, HUB_ALONE, token)
                pen_routes(report, HUB_ALONE, token, True, homes["hub"] / "data")
                parent_backend(report, HUB_ALONE, token)
                report.say("the hub instance's log, the last lines:")
                tail(report, log)
        secure = int(GATEWAY_PORTS["PEN_HUB_REVIVAL_HTTPS_PORT"])
        with alone(
            report,
            release,
            env,
            "pen_hub.revival",
            homes["gateway"],
            f"{GATEWAY_ALONE}/health",
            GATEWAY_PORTS,
            **common,
        ) as (_, log, _, up):
            if up:
                ca = certs / "revival_root_ca.pem"
                gateway(report, GATEWAY_ALONE, f"https://{GATEWAY}:{secure}", ca, True)
                certificates(report, certs, secure)
                report.say("the gateway instance's log, the last lines:")
                tail(report, log)
        fallback(report, release, env, work, **common)
        pages(report, release, env, homes["pages"], **common)


def main() -> int:
    parser = argparse.ArgumentParser(description="the live checks of a deploy")
    parser.add_argument("--env", default=str(ROOT / "shared" / "env"), help="the environment file")
    parser.add_argument(
        "--data", default=str(ROOT / "shared" / "data"), help="the hub's data directory"
    )
    parser.add_argument("--base", default="http://127.0.0.1:8790", help="the hub's HTTP door")
    parser.add_argument(
        "--release", default=str(ROOT / "current"), help="a release directory, for --rehearse"
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="on the hub and the gateway as they serve: also file a memo and lookups, and ask "
        "the brain (they stay in the child's records and conversation); --rehearse never does",
    )
    parser.add_argument(
        "--no-write",
        action="store_true",
        help="kept for older commands: it is what happens without --write",
    )
    parser.add_argument(
        "--rehearse",
        action="store_true",
        help="everything on instances of --release, with --env; the hub and the gateway as "
        "they serve are asked nothing, --only is not looked at",
    )
    parser.add_argument(
        "--only",
        default="",
        help="a comma-separated subset of door,pen,gateway,certs,backend; none for no part",
    )
    args = parser.parse_args()
    env_file = Path(args.env).resolve()
    env = shell_env(env_file)
    token = env["PEN_HUB_API_TOKEN"]
    release = Path(args.release).resolve()
    report = Report()
    for name, value in env.items():
        if any(mark in name for mark in SECRET_MARKS):
            report.hush(name, value)
    if args.rehearse and args.write:
        parser.error("--rehearse files and asks on its own instances: --write is not for it")
    write = args.write
    parts: dict[str, Callable[[], None]] = {
        "door": lambda: hub_door(report, args.base, token),
        "pen": lambda: pen_routes(report, args.base, token, write, Path(args.data)),
        "gateway": lambda: gateway(
            report,
            "http://127.0.0.1",
            f"https://{GATEWAY}",
            CERTS / "revival_root_ca.pem",
            write,
        ),
        "certs": lambda: certificates(report, CERTS, 443),
        "backend": lambda: parent_backend(report, args.base, token),
    }
    wanted = [] if args.only == "none" else args.only.split(",") if args.only else list(parts)
    unknown = [part for part in wanted if part not in parts]
    if unknown:
        parser.error(f"--only knows {', '.join(parts)} and none, not {', '.join(unknown)}")
    report.say(
        f"deploy/203/checks.py on {socket.gethostname()} at {time.strftime('%Y-%m-%d %H:%M:%S')}"
    )
    if args.rehearse:
        report.say(
            f"rehearsal of {release.name} with {env_file.name} ({len(env)} settings); "
            "the hub and the gateway as they serve are not asked"
        )
    else:
        how = f"hub {args.base}; release {release.name}; checks {', '.join(wanted) or 'none'}"
        report.say(
            how + (" (--write)" if write else " (a smoke test: nothing filed, nothing asked)")
        )
    started = time.perf_counter()
    if args.rehearse:
        rehearse(report, env, release, token)
    else:
        for part in wanted:
            parts[part]()
    report.say()
    report.say(f"{report.ok} ok, {report.failed} failed, in {time.perf_counter() - started:.0f} s")
    # Nothing of a secret may be left in what was said.
    text = "\n".join(report.lines)
    left = sorted({name for value, name in report.secrets.items() if value in text})
    if left:
        print(f"NOT EVIDENCE: the output holds a value of {', '.join(left)}", file=sys.stderr)
        return 2
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
