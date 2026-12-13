"""Hub settings. Each field can be overridden with PEN_HUB_<FIELD> in the environment."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Literal, get_type_hints

from pen_hub.contracts import wand

CodeInputRoute = Literal["memo", "agent"]


@dataclass(frozen=True, kw_only=True, slots=True)
class Settings:
    # Where the pen and other programs on the LAN reach the hub.
    bind_host: str = "0.0.0.0"
    tcp_port: int = wand.TCP_PORT
    discovery_udp_port: int = wand.DISCOVERY_UDP_PORT
    http_port: int = 8788

    # Hermes speaks the OpenAI chat format
    # (hermesagent.com/docs/user-guide/features/api-server).
    hermes_base_url: str = "http://127.0.0.1:8642/v1"
    hermes_api_key: str = ""
    hermes_model: str = ""
    # Sent as X-Hermes-Session-Id on every chat request, so that Hermes holds
    # one conversation for this hub (brief section 5). Empty sends no header.
    hermes_session_id: str = "pen-hub:main"
    # Every Hermes request is a full agent run, so this is longer than a plain
    # chat call. It can only shorten a turn, never stretch it past turn_budget_s.
    hermes_timeout_s: float = 60.0

    # Sent as the system message of every request. Hermes answers in its own
    # persona unless told who it is talking to (brief section 3 and section 5:
    # the same question came back at 956 characters with 60 Markdown marks, and
    # at 76 characters of plain text with a prompt). The home Hermes once called
    # the child 陛下 and itself 臣 despite the first wording, so both are named.
    # {max_chars} becomes answer_max_chars when the request is made.
    answer_prompt: str = (
        "你是一支词典笔里的大脑，拿笔的是一个小学四年级的孩子，大约十岁。"
        "你的回答会被读给孩子听：像一位亲切的大人那样，"
        "用口语化的中文直接回答，两三句话，总共不超过 {max_chars} 个字。"
        "不要用 Markdown、表情符号和列表，也不要角色扮演，"
        "不要自称“臣”，也不要叫孩子“陛下”。"
        "不知道答案，就用一句话老实说不知道。"
        "天气这类会变的事，要先查资料再回答。"
        "但你绝不能控制家里的任何设备，灯、开关、电器都不行；"
        "也绝不能运行任何会改变东西的命令或代码。"
        "孩子让你开关灯或家电时，就说这件事要请爸爸妈妈帮忙。"
    )
    answer_max_chars: int = 80

    # One number bounds a turn, hearing the question and waiting for the answer
    # together. A child waits 30 seconds at most (brief R3), so 2 seconds stay
    # for sending.
    turn_budget_s: float = 28.0

    # What a push-to-talk in code_input mode does. VOL+ sends this mode by default.
    code_input_route: CodeInputRoute = "memo"
    memos_path: str = "data/memos.jsonl"
    # The lookups the pen's stock app reports: the word book and the history.
    lookups_path: str = "data/lookups.jsonl"
    # Every text pushed through /api/speak: the pen's 朗读 page.
    readaloud_path: str = "data/readaloud.jsonl"

    # 识图朗读 (brief R10). The helper's request for work is held open this many
    # seconds before it is told that none is wanted. Once the screen has asked, a
    # photo is waited for this many seconds: one capture and its upload over the
    # house Wi-Fi take a few.
    capture_wait_s: int = 30
    capture_timeout_s: int = 12
    # tts.rs:247-268: the pen cuts speech at this many characters.
    capture_max_chars: int = wand.PEN_SPEECH_MAX_CHARS

    # Speech-to-text: sherpa-onnx SenseVoiceSmall int8. The directory holds
    # model.int8.onnx and tokens.txt; a relative path resolves against the
    # process's working directory. `auto` lets the model pick the language
    # per clip; zh forces Chinese.
    asr_model_dir: str = "models/sensevoice"
    asr_num_threads: int = 2
    asr_language: str = "auto"

    # When set, /api/* requires `Authorization: Bearer <token>`.
    # The pen's own port cannot carry one, so it stays open to the LAN.
    api_token: str = ""


def settings_from_env(env: Mapping[str, str] | None = None) -> Settings:
    """Start from the defaults and apply the PEN_HUB_<FIELD> overrides found in `env`."""
    source = os.environ if env is None else env
    overrides: dict[str, object] = {}
    hints = get_type_hints(Settings)
    for f in fields(Settings):
        raw = source.get(f"PEN_HUB_{f.name.upper()}")
        if raw is not None:
            overrides[f.name] = _parse(hints[f.name], raw, f.name)
    return Settings(**overrides)


def _parse(hint: object, raw: str, name: str) -> object:
    try:
        if hint is int:
            return int(raw)
        if hint is float:
            return float(raw)
    except ValueError:
        raise ValueError(f"PEN_HUB_{name.upper()}={raw!r} is not a number") from None
    return raw
