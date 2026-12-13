"""Run one batch of work on the home server through Hermes.

The server at 192.168.50.203 has no SSH. Hermes, the agent on it, saves a
script, runs it and returns the output. Nothing on the way back has to be
trusted, because:

- the script carries the SHA-256 of its own text and refuses to run when what
  was saved differs from it by one byte;
- its output comes back between two sentinel lines with a SHA-256 and a byte
  count, both checked here.

A verdict is VERIFIED (the script ran and its output arrived unchanged),
ALTERED (something changed on the way; read the text, but do not quote it as
exact), or NOT RUN.

The key comes from HERMES_API_KEY, or from the file named by
PEN_HUB_HERMES_KEY_FILE (the line starting `API密钥:`). This tool never prints
it and never writes it anywhere.

Usage:
    uv run python scripts/hermes_run.py prompt "list the files in ~/Library/LaunchAgents"
    uv run python scripts/hermes_run.py script probe.sh [--save DIR] [--timeout 600]

A script must not call `exit` and must not read stdin: its output is captured
first and printed after it ends. Both ends squeeze runs of blanks into one
space and drop blank lines before hashing, because a model relaying text may
collapse a double space. VERIFIED therefore means every other byte arrived, in
order.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_BASE_URL = "http://192.168.50.203:8642/v1"
DEFAULT_KEY_FILE = Path.home() / "SynologyDrive/secrets/xiaosi-api-access.txt"

BEGIN = "___PEN_HUB_BEGIN___"
END = "___PEN_HUB_END___"
REFUSED = "___PEN_HUB_INTEGRITY_FAILED___"
NOT_A_FILE = "___PEN_HUB_NOT_RUN_FROM_A_FILE___"
SELF_HASH_LINE = "__SELF_SHA__"
EXIT_INTEGRITY = 97
EXIT_NOT_A_FILE = 96

_HEAD = """#!/bin/bash
__SELF_SHA__=""
set -u
[ -f "$0" ] || {{ echo "{not_a_file}"; exit {exit_not_a_file}; }}
actual="$(grep -v '^__SELF_SHA__=' "$0" | shasum -a 256 | cut -d' ' -f1)"
[ "$actual" = "$__SELF_SHA__" ] || {{ echo "{refused}"; exit {exit_integrity}; }}
LOG="$(mktemp -t penhub)"
trap 'rm -f "$LOG"' EXIT
{{
"""
_TAIL = """
}} >"$LOG" 2>&1
RC=$?
SQUEEZE='{{ gsub(/[ \\t\\r]+/, " "); sub(/^ /, ""); sub(/ $/, "");'
SQUEEZE="$SQUEEZE"' if ($0 != "") print }}'
BODY="$(awk "$SQUEEZE" "$LOG")"
SHA="$(printf '%s' "$BODY" | shasum -a 256 | cut -d' ' -f1)"
SIZE="$(printf '%s' "$BODY" | wc -c | tr -d ' ')"
echo "{begin}"
printf '%s\\n' "$BODY"
printf '%s rc=%s sha256=%s bytes=%s\\n' "{end}" "$RC" "$SHA" "$SIZE"
"""

INSTRUCTION = """在这台机器上原样执行下面的脚本，并原样返回它的输出。

步骤：
1. 把两条分界线之间的内容逐字节保存成一个临时文件，扩展名 .sh。
   不要改写，不要重新排版，不要增删任何一行或任何空格。
2. 用 bash 运行这个文件。
3. 只回复脚本输出的全部内容，放在一个代码块里。不要总结，不要省略，不要加说明。
只运行一次。脚本失败或中途出错时，不要重试，也不要做脚本之外的任何补救，
只回复 SCRIPT FAILED 和你看到的输出。

===== SCRIPT BEGIN =====
{script}
===== SCRIPT END ====="""

_REPORT = re.compile(
    re.escape(BEGIN)
    + r"\r?\n(.*?)\r?\n"
    + re.escape(END)
    + r" rc=(\d+) sha256=([0-9a-f]{64}) bytes=(\d+)",
    re.DOTALL,
)


def _head() -> str:
    return _HEAD.format(
        not_a_file=NOT_A_FILE,
        exit_not_a_file=EXIT_NOT_A_FILE,
        refused=REFUSED,
        exit_integrity=EXIT_INTEGRITY,
    )


def _tail() -> str:
    return _TAIL.format(begin=BEGIN, end=END)


def wrap(script: str) -> str:
    """Put a script inside the self-checking envelope, with its own hash filled in."""
    body = _head() + script
    if not body.endswith("\n"):
        body += "\n"
    body += _tail()
    lines = body.split("\n")
    without_hash_line = "\n".join(
        line for line in lines if not line.startswith(SELF_HASH_LINE + "=")
    )
    digest = hashlib.sha256(without_hash_line.encode()).hexdigest()
    return body.replace(f'{SELF_HASH_LINE}=""', f'{SELF_HASH_LINE}="{digest}"', 1)


def unwrap(wrapped: str) -> str:
    """The operator's script back out of an envelope, for display."""
    head, tail = _head(), _tail()
    first_line, _, after_first = head.partition("\n")
    _, _, after_hash_line = after_first.partition("\n")
    opened = first_line + "\n" + SELF_HASH_LINE + '="'
    if not (wrapped.startswith(opened) and wrapped.endswith(tail)):
        raise ValueError("not an envelope made by this tool")
    rest = wrapped[: -len(tail)]
    rest = rest[rest.index("\n", len(opened)) + 1 :]
    if not rest.startswith(after_hash_line):
        raise ValueError("not an envelope made by this tool")
    return rest[len(after_hash_line) :]


class Verdict:
    def __init__(self, state: str, text: str = "", rc: int | None = None, note: str = "") -> None:
        self.state = state
        self.text = text
        self.rc = rc
        self.note = note

    def __str__(self) -> str:
        line = f"{self.state}"
        if self.rc is not None:
            line += f" rc={self.rc}"
        return f"{line} {self.note}".rstrip()


def judge(answer: str) -> Verdict:
    """Read what came back the way the envelope wrote it."""
    if NOT_A_FILE in answer:
        return Verdict("NOT RUN", note="the agent did not run it as a saved file")
    if REFUSED in answer:
        return Verdict(
            "ALTERED", note="the script refused to run: what was saved is not what was sent"
        )
    if BEGIN not in answer:
        return Verdict("NOT RUN", text=answer.strip(), note="no sentinel in the answer")
    found = _REPORT.search(answer)
    if found is None:
        return Verdict(
            "NOT RUN", text=answer.strip(), note="the report is cut off before its end line"
        )
    text, rc, sha256, size = (
        found.group(1),
        int(found.group(2)),
        found.group(3),
        int(found.group(4)),
    )
    data = squeeze(text).encode()
    if hashlib.sha256(data).hexdigest() != sha256 or len(data) != size:
        got = f"{len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()[:12]}"
        return Verdict(
            "ALTERED",
            text,
            rc,
            f"the output changed on the way back: received {got}, the server reported {size} bytes"
            f" and sha256 {sha256[:12]}",
        )
    return Verdict("VERIFIED", text, rc)


_BLANK_RUN = re.compile(r"[ \t\r]+")


def squeeze(text: str) -> str:
    """The same form the envelope hashes in: one space for a run of blanks, no
    blanks at a line's edges, no blank lines."""
    lines = [_BLANK_RUN.sub(" ", line).strip(" ") for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def load_key(env: dict[str, str] | None = None) -> str:
    source = os.environ if env is None else env
    key = source.get("HERMES_API_KEY", "").strip()
    if key:
        return key
    path = Path(source.get("PEN_HUB_HERMES_KEY_FILE") or DEFAULT_KEY_FILE)
    no_key = SystemExit(
        "no Hermes key: set HERMES_API_KEY, or point PEN_HUB_HERMES_KEY_FILE at the key file"
    )
    try:
        lines = path.read_text(encoding="utf-8").split("\n")
    except OSError:
        raise no_key from None
    for line in lines:
        found = re.match(r"API密钥[:：]\s*(\S+)", line)
        if found:
            return found.group(1)
    raise no_key


def ask(
    question: str, *, base_url: str, key: str, model: str, timeout: float
) -> tuple[str, dict[str, Any], float]:
    """One agent turn. Returns its answer, the raw response and the seconds it took."""
    body = {"model": model, "messages": [{"role": "user", "content": question}]}
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise SystemExit(
            f"hermes answered {error.code}: {error.read(300).decode('utf-8', 'replace')}"
        ) from None
    except TimeoutError:
        raise SystemExit(f"hermes gave no answer within {timeout:g} s") from None
    content = payload["choices"][0]["message"].get("content")
    if not isinstance(content, str):
        raise SystemExit(
            f"hermes returned no text answer: {json.dumps(payload, ensure_ascii=False)[:300]}"
        )
    return content, payload, time.perf_counter() - started


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--base-url", default=os.environ.get("HERMES_BASE_URL", DEFAULT_BASE_URL))
    parser.add_argument("--model", default=os.environ.get("HERMES_MODEL", "hermes-agent"))
    per_run = argparse.ArgumentParser(add_help=False)
    per_run.add_argument(
        "--timeout", type=float, default=600.0, help="seconds to wait for the whole answer"
    )
    per_run.add_argument(
        "--save", type=Path, help="a directory for the script sent and the raw answer"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser(
        "prompt", parents=[per_run], help="one question, the answer printed as it came"
    )
    one.add_argument("text")
    two = sub.add_parser(
        "script", parents=[per_run], help="a bash file to run on the server, its output checked"
    )
    two.add_argument("path", type=Path)
    args = parser.parse_args(argv)

    if args.save:
        args.save.mkdir(parents=True, exist_ok=True)
    if args.command == "prompt":
        answer, payload, seconds = ask(
            args.text,
            base_url=args.base_url,
            key=load_key(),
            model=args.model,
            timeout=args.timeout,
        )
        if args.save:
            (args.save / "answer.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=1)
            )
        print(f"[{seconds:.1f} s] {answer}")
        return 0

    envelope = wrap(args.path.read_text(encoding="utf-8"))
    if args.save:
        (args.save / "sent.sh").write_text(envelope, encoding="utf-8", newline="\n")
    sent_sha256 = hashlib.sha256(envelope.encode()).hexdigest()[:12]
    print(f"sent: {args.path.name}, {len(envelope)} bytes, sha256 {sent_sha256}")
    answer, payload, seconds = ask(
        INSTRUCTION.format(script=envelope),
        base_url=args.base_url,
        key=load_key(),
        model=args.model,
        timeout=args.timeout,
    )
    if args.save:
        (args.save / "answer.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1))
    verdict = judge(answer)
    print(f"--- {verdict} after {seconds:.1f} s ---")
    print(verdict.text if verdict.text else answer.strip())
    return 0 if verdict.state == "VERIFIED" else 1


if __name__ == "__main__":
    sys.exit(main())
