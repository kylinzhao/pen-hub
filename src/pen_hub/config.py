"""Hub settings. Each field can be overridden with PEN_HUB_<FIELD> in the environment."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from typing import Literal, get_origin, get_type_hints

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

    # Optional Anthropic-Messages fallback (such as GLM over its Anthropic API)
    # used when Hermes fails, returns nothing, or stalls past fallback_after_s.
    # Both fallback_base_url and fallback_api_key must be set to enable it.
    fallback_base_url: str = ""
    fallback_api_key: str = ""
    fallback_model: str = "glm-4.5-air"
    fallback_after_s: float = 12.0
    # Optional Tencent Yuanbao SearchPro key. When set alongside the Anthropic
    # fallback, Q&A fallback requests expose a `web_search` tool so live facts
    # (weather, dates, news) still work when Hermes is unavailable.
    wsa_api_key: str = ""
    wsa_base_url: str = "https://api.wsa.cloud.tencent.com/SearchPro"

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
    answer_max_chars: int = 200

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
    # The word books the parent imports for 听写, and the marks of every round.
    wordbooks_path: str = "data/wordbooks.jsonl"
    dictation_path: str = "data/dictation.jsonl"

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

    # The revival gateway, `python -m pen_hub.revival`, answers the stock app's
    # dead Sogou cloud. The stock app reaches 80 and 443 once /etc/hosts on the
    # pen points Sogou's domains at this machine (PROTOCOL_REPORT.md section 2).
    # 8780 and 8783 are the same gateway on the two ports upstream added beside
    # them (sogou_revival_server.py:1349-1350).
    revival_http_port: int = 80
    revival_https_port: int = 443
    revival_companion_http_port: int = 8780
    revival_companion_https_port: int = 8783
    # A question waits turn_budget_s, the same number as in wand mode. Nobody
    # has measured how long the stock app itself waits (brief section 7, N2).
    # Hermes needs 4.1 s for a translation, so that wait is shorter.
    translate_timeout_s: float = 15.0
    # faster-whisper hears the stock app's languages other than zh, en, ja, ko
    # and yue, which SenseVoice covers from asr_model_dir. A name is downloaded
    # from Hugging Face the first time it is heard; a directory is read as it is.
    whisper_model: str = "base"
    # MP3s are made with this program. `ffmpeg` is looked up on PATH.
    ffmpeg_path: str = "ffmpeg"
    # The gateway's certificate set, made once by `python -m pen_hub.revival
    # --make-certs`. The pen trusts the root CA in it, so copy the directory to
    # the server before its first start instead of letting it make another.
    revival_certs_dir: str = "data/revival-certs"
    # What the pen says when Hermes fails. 问百科 answers in Chinese and reads
    # `zh`. 对话翻译 reads the entry of the language the pen asked for, and
    # `en` when that language has none: the voice is the target language's, and
    # an English sentence is what every neural voice can pronounce.
    revival_fail_texts: dict[str, str] = field(
        default_factory=lambda: {
            "zh": "家里的大脑现在没有回应，请稍后再问一次。",
            "en": "The brain at home is not answering right now. Please ask again later.",
            "ja": "家の脳が今、応答していません。少し後でもう一度聞いてください。",
            "fr": "Le cerveau de la maison ne répond pas pour le moment. Réessayez plus tard.",
        }
    )

    # The hash of the owner's passphrase, as `python -m pen_hub.owner_hash` prints
    # it: scrypt$N$r$p$<hex salt>$<hex hash>. The owner's backend asks for the
    # passphrase because it shows the child's records and can make the pen speak
    # (brief section 8). While this is empty, the backend stays shut.
    owner_password_hash: str = ""

    # The revival gateway's test address on this machine. It answers 204 when it
    # runs, which is what the pen reads as the internet being there.
    gateway_test_url: str = "http://127.0.0.1/tr/wifi/test.do"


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
    setting = f"PEN_HUB_{name.upper()}={raw!r}"
    if hint is int or hint is float:
        try:
            return hint(raw)
        except ValueError:
            raise ValueError(f"{setting} is not a number") from None
    if get_origin(hint) is dict:
        try:
            value = json.loads(raw)
        except ValueError:
            value = None
        if not _is_texts(value):
            wanted = "a JSON object from language codes to sentences, with en and zh"
            raise ValueError(f"{setting} is not {wanted}")
        return value
    return raw


# 问百科 reads the zh entry and every other language falls back to en, so a
# table without either would fail inside the route that handles a failure.
def _is_texts(value: object) -> bool:
    if not isinstance(value, dict):
        return False
    strings = all(isinstance(k, str) and isinstance(v, str) for k, v in value.items())
    return strings and "en" in value and "zh" in value
