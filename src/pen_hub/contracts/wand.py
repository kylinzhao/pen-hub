"""Wire contract between the TR205 pen daemon (`vibewandd`) and its host.

Every shape is transcribed from vibe-coding-wand at commit f41acac. The
citation after a shape names the pen-daemon line that sends or consumes it,
so an upstream change can be traced to the line that moved. The full
narrative contract is in docs/research/wand-protocol.md.

Framing is newline-delimited UTF-8 JSON over TCP (transport.rs:67-71).
Discovery is one UDP datagram to port 8767 (transport.rs:271-318).
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any, Literal

WandMode = Literal["code_input", "agent_chat"]
NotifyMode = Literal["off", "chime", "tts"]
ChimeKind = Literal["complete", "approval", "deny", "info"]
HostStatus = Literal["idle", "running"]

TCP_PORT = 8766
DISCOVERY_UDP_PORT = 8767
DISCOVERY_MAGIC = "VIBEWAND_DISCOVER"
DISCOVERY_REPLY_MAGIC = "VIBEWAND_HOST"
PTT_AUDIO_FORMAT = "wav_s16le_16k"
SAMPLE_RATE = 16_000
BYTES_PER_SECOND = SAMPLE_RATE * 2
# audio.rs:15 — PCM shorter than this (160 ms) is dropped and no ptt_audio is sent.
MIN_PCM_BYTES = 5120
# audio.rs:14 — capture stops at 60 s of PCM.
MAX_PCM_BYTES = 60 * BYTES_PER_SECOND
# tts.rs:247-268 — the pen's own TTS truncates text to this many characters.
PEN_SPEECH_MAX_CHARS = 140

_MODES = ("code_input", "agent_chat")
_NOTIFY_MODES = ("off", "chime", "tts")
_WAV_MAGIC = b"RIFF"

Parser = Callable[[dict[str, Any]], Any]


# ---------------------------------------------------------------- pen -> host


@dataclass(frozen=True, kw_only=True, slots=True)
class Unknown:
    """A line this side does not understand. Upstream drops these silently (server.py:1701)."""

    type: str
    reason: str


@dataclass(frozen=True, kw_only=True, slots=True)
class Hello:  # main.rs:833-843
    device: str
    transport: str
    battery: int | None
    charging: bool | None
    volume: int | None
    mode: WandMode | None
    bt_mac: str


@dataclass(frozen=True, kw_only=True, slots=True)
class Heartbeat:  # main.rs:975-982, every 10 s while connected
    battery: int | None
    charging: bool | None
    volume: int | None
    mode: WandMode | None
    bt_mac: str


@dataclass(frozen=True, kw_only=True, slots=True)
class Pong: ...


@dataclass(frozen=True, kw_only=True, slots=True)
class PttStart:  # main.rs:1772-1774, a volume key went down
    mode: WandMode


@dataclass(frozen=True, kw_only=True, slots=True)
class PttAudio:  # main.rs:1798-1801, the key came up: one whole WAV
    mode: WandMode
    format: str
    wav: bytes


@dataclass(frozen=True, kw_only=True, slots=True)
class KeyAction:  # main.rs:1381-1386, 1497-1502
    key: str
    mode: str
    action: str


@dataclass(frozen=True, kw_only=True, slots=True)
class ModeChange:  # main.rs:1830-1834
    mode: WandMode | None


@dataclass(frozen=True, kw_only=True, slots=True)
class ApprovalReply:  # main.rs:1851-1856
    id: str
    decision: str


@dataclass(frozen=True, kw_only=True, slots=True)
class VolumeChange:  # main.rs:1616-1618
    volume: int | None


@dataclass(frozen=True, kw_only=True, slots=True)
class NotifySettings:  # main.rs:1639-1643
    notify_on_complete: str
    notify_on_approval: str


@dataclass(frozen=True, kw_only=True, slots=True)
class SwitchConversation:  # main.rs:1700-1705
    id: str
    title: str


@dataclass(frozen=True, kw_only=True, slots=True)
class SendQueuedNow: ...  # main.rs:1583-1585


@dataclass(frozen=True, kw_only=True, slots=True)
class DeleteQueuedMsg: ...  # main.rs:1591-1593


@dataclass(frozen=True, kw_only=True, slots=True)
class RefreshConversations: ...  # main.rs:1714-1716


PenMessage = (
    Hello
    | Heartbeat
    | Pong
    | PttStart
    | PttAudio
    | KeyAction
    | ModeChange
    | ApprovalReply
    | VolumeChange
    | NotifySettings
    | SwitchConversation
    | SendQueuedNow
    | DeleteQueuedMsg
    | RefreshConversations
    | Unknown
)


def _str(raw: dict[str, Any], key: str, default: str = "") -> str:
    value = raw.get(key)
    return value if isinstance(value, str) else default


def _str_or_none(raw: dict[str, Any], key: str) -> str | None:
    value = raw.get(key)
    return value if isinstance(value, str) else None


def _int(raw: dict[str, Any], key: str) -> int | None:
    value = raw.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _bool(raw: dict[str, Any], key: str) -> bool | None:
    value = raw.get(key)
    return value if isinstance(value, bool) else None


def _wand_mode(raw: dict[str, Any], key: str) -> WandMode | None:
    value = raw.get(key)
    return value if value in _MODES else None


def _known_mode(raw: dict[str, Any]) -> WandMode:
    mode = _wand_mode(raw, "mode")
    if mode is None:
        raise ValueError(f"unknown mode {raw.get('mode')!r}")
    return mode


def _hello(raw: dict[str, Any]) -> Hello:
    return Hello(
        device=_str(raw, "device", "TR205"),
        transport=_str(raw, "transport", "wifi"),
        battery=_int(raw, "battery"),
        charging=_bool(raw, "charging"),
        volume=_int(raw, "volume"),
        mode=_wand_mode(raw, "mode"),
        bt_mac=_str(raw, "bt_mac"),
    )


def _heartbeat(raw: dict[str, Any]) -> Heartbeat:
    return Heartbeat(
        battery=_int(raw, "battery"),
        charging=_bool(raw, "charging"),
        volume=_int(raw, "volume"),
        mode=_wand_mode(raw, "mode"),
        bt_mac=_str(raw, "bt_mac"),
    )


def _ptt_audio(raw: dict[str, Any]) -> PttAudio:
    mode = _known_mode(raw)
    audio_b64 = _str(raw, "audio_b64")
    if not audio_b64:
        raise ValueError("ptt_audio without audio_b64")
    try:
        wav = base64.b64decode(audio_b64, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("audio_b64 is not base64") from None
    if not wav.startswith(_WAV_MAGIC):
        raise ValueError("audio is not a RIFF/WAV file")
    return PttAudio(mode=mode, format=_str(raw, "format", PTT_AUDIO_FORMAT), wav=wav)


def _key_action(raw: dict[str, Any]) -> KeyAction:
    return KeyAction(key=_str(raw, "key"), mode=_str(raw, "mode"), action=_str(raw, "action"))


def _switch_conversation(raw: dict[str, Any]) -> SwitchConversation:
    return SwitchConversation(id=_str(raw, "id"), title=_str(raw, "title"))


_PEN_PARSERS: dict[str, Parser] = {
    "hello": _hello,
    "heartbeat": _heartbeat,
    "pong": lambda raw: Pong(),
    "ptt_start": lambda raw: PttStart(mode=_known_mode(raw)),
    "ptt_audio": _ptt_audio,
    "key_action": _key_action,
    "mode_change": lambda raw: ModeChange(mode=_wand_mode(raw, "mode")),
    "approval_reply": lambda raw: ApprovalReply(id=_str(raw, "id"), decision=_str(raw, "decision")),
    "volume_change": lambda raw: VolumeChange(volume=_int(raw, "volume")),
    "notify_settings": lambda raw: NotifySettings(
        notify_on_complete=_str(raw, "notify_on_complete"),
        notify_on_approval=_str(raw, "notify_on_approval"),
    ),
    "switch_conversation": _switch_conversation,
    "send_queued_now": lambda raw: SendQueuedNow(),
    "delete_queued_msg": lambda raw: DeleteQueuedMsg(),
    "refresh_conversations": lambda raw: RefreshConversations(),
}


def _decode(line: str | bytes, parsers: dict[str, Parser]) -> dict[str, Any] | Unknown:
    try:
        raw = json.loads(line)
    except ValueError:
        return Unknown(type="", reason="invalid json")
    if not isinstance(raw, dict):
        return Unknown(type="", reason="not an object")
    msg_type = raw.get("type")
    if not isinstance(msg_type, str):
        return Unknown(type="", reason="missing type")
    if msg_type not in parsers:
        return Unknown(type=msg_type, reason="unknown type")
    return raw


def parse_pen_line(line: str | bytes) -> PenMessage:
    """Parse one line from the pen. Never raises: anything malformed becomes Unknown."""
    raw = _decode(line, _PEN_PARSERS)
    if isinstance(raw, Unknown):
        return raw
    msg_type = raw["type"]
    try:
        return _PEN_PARSERS[msg_type](raw)
    except ValueError as exc:
        return Unknown(type=msg_type, reason=str(exc))


# ---------------------------------------------------------------- host -> pen


class HostMessage:
    """Base for messages the hub sends.

    A None field is left out of the JSON, which keeps the pen's current value for it.
    """

    TYPE: str

    def to_json(self) -> dict[str, Any]:
        fields = {k: v for k, v in asdict(self).items() if v is not None}
        return {"type": self.TYPE, **fields}

    def to_line(self) -> str:
        # Same encoding as host-bridge (transports.py:68-69).
        return json.dumps(self.to_json(), ensure_ascii=False, separators=(",", ":")) + "\n"


@dataclass(frozen=True, kw_only=True, slots=True)
class State(HostMessage):  # main.rs:1082-1159
    """HUD state. `focus` is the headline. The pen ignores empty strings."""

    TYPE = "state"

    # "running" is the only value the HUD animates (Main.qml:142,166).
    status: HostStatus = "idle"
    model: str | None = None
    quota_pct: int | None = None
    quota_label: str | None = None
    focus: str | None = None
    last_text: str | None = None
    # These two are cleared by an empty string, not by None.
    queued_text: str | None = None
    conversation_title: str | None = None
    # main.rs:1140-1142 — any JSON array, handed to the screen with every string
    # stripped of the glyphs the pen's font lacks. Absent keeps the pen's value.
    conversations: list[Any] | None = None
    notify_on_complete: NotifyMode | None = None
    notify_on_approval: NotifyMode | None = None
    mode: WandMode | None = None
    # Non-empty text is spoken by the pen the moment this message arrives.
    speak: str = ""


@dataclass(frozen=True, kw_only=True, slots=True)
class TtsSpeak(HostMessage):  # main.rs:1219-1226
    """Text for the pen's own offline TTS, which truncates past PEN_SPEECH_MAX_CHARS."""

    TYPE = "tts_speak"

    text: str


@dataclass(frozen=True, kw_only=True, slots=True)
class PlayWav(HostMessage):  # main.rs:1228-1237, 16 kHz mono S16_LE WAV
    TYPE = "play_wav"

    wav: bytes

    def to_json(self) -> dict[str, Any]:
        audio_b64 = base64.b64encode(self.wav).decode("ascii")
        return {"type": self.TYPE, "audio_b64": audio_b64}


@dataclass(frozen=True, kw_only=True, slots=True)
class PlayChime(HostMessage):  # main.rs:1194-1203
    TYPE = "play_chime"

    kind: ChimeKind = "complete"


@dataclass(frozen=True, kw_only=True, slots=True)
class SetVolume(HostMessage):  # main.rs:1250-1261
    TYPE = "set_volume"

    volume: int


@dataclass(frozen=True, kw_only=True, slots=True)
class KeyBindings(HostMessage):  # server.py:1363-1370, applied at main.rs:331-356
    """Slot values are daemon action strings: ptt_code_input, ptt_agent_chat, switch_stock,
    toggle_mode, or anything else, which the pen forwards to the host as a KeyAction."""

    TYPE = "key_bindings"

    default_mode: dict[str, str]


@dataclass(frozen=True, kw_only=True, slots=True)
class ApprovalRequest(HostMessage):  # main.rs:1162-1192
    """An allow/deny modal. With both speak and chime absent the pen announces "请审批"."""

    TYPE = "approval_request"

    id: str
    summary: str
    timeout: int = 45
    tool: str = "Command"
    command: str = ""
    speak: str | None = None
    chime: str | None = None


@dataclass(frozen=True, kw_only=True, slots=True)
class ApprovalClear(HostMessage):  # main.rs:1205-1217, an empty id clears any modal
    TYPE = "approval_clear"

    id: str = ""


@dataclass(frozen=True, kw_only=True, slots=True)
class Ping(HostMessage):  # main.rs:1278-1283
    TYPE = "ping"


HostWireMessage = (
    State
    | TtsSpeak
    | PlayWav
    | PlayChime
    | SetVolume
    | KeyBindings
    | ApprovalRequest
    | ApprovalClear
    | Ping
)


def _require_int(raw: dict[str, Any], key: str) -> int:
    value = _int(raw, key)
    if value is None:
        raise ValueError(f"{key} is missing or not a number")
    return value


def _chime_kind(raw: dict[str, Any]) -> ChimeKind:
    # The pen folds its aliases this way (main.rs:1195-1199).
    kind = _str(raw, "kind", "info")
    folded = {"done": "complete", "allow": "complete", "alert": "approval", "error": "deny"}
    return folded.get(kind, kind)  # type: ignore[no-any-return]


def _notify_mode(raw: dict[str, Any], key: str) -> NotifyMode | None:
    value = raw.get(key)
    if value is None or value in _NOTIFY_MODES:
        return value
    raise ValueError(f"{key}={value!r} is not a notify mode")


def _string_values(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValueError("default_mode is not an object")
    return {k: v for k, v in value.items() if isinstance(k, str) and isinstance(v, str)}


def _array_or_none(raw: dict[str, Any], key: str) -> list[Any] | None:
    # The pen takes the value only when it is an array (main.rs:1140).
    value = raw.get(key)
    return value if isinstance(value, list) else None


_HOST_PARSERS: dict[str, Parser] = {
    "state": lambda raw: State(
        status=_str(raw, "status", "idle"),
        model=_str_or_none(raw, "model"),
        quota_pct=_int(raw, "quota_pct"),
        quota_label=_str_or_none(raw, "quota_label"),
        focus=_str_or_none(raw, "focus"),
        last_text=_str_or_none(raw, "last_text"),
        queued_text=_str_or_none(raw, "queued_text"),
        conversation_title=_str_or_none(raw, "conversation_title"),
        conversations=_array_or_none(raw, "conversations"),
        notify_on_complete=_notify_mode(raw, "notify_on_complete"),
        notify_on_approval=_notify_mode(raw, "notify_on_approval"),
        mode=_wand_mode(raw, "mode"),
        speak=_str(raw, "speak"),
    ),
    "tts_speak": lambda raw: TtsSpeak(text=_str(raw, "text")),
    "play_wav": lambda raw: PlayWav(wav=_wav(raw)),
    "play_chime": lambda raw: PlayChime(kind=_chime_kind(raw)),
    "set_volume": lambda raw: SetVolume(volume=_require_int(raw, "volume")),
    "key_bindings": lambda raw: KeyBindings(default_mode=_string_values(raw.get("default_mode"))),
    "approval_request": lambda raw: ApprovalRequest(
        id=_str(raw, "id", "req-0"),
        summary=_str(raw, "summary", "请求执行敏感操作"),
        timeout=_int(raw, "timeout") or 45,
        tool=_str(raw, "tool", "Command"),
        command=_str(raw, "command"),
        speak=_str_or_none(raw, "speak"),
        chime=_str_or_none(raw, "chime"),
    ),
    "approval_clear": lambda raw: ApprovalClear(id=_str(raw, "id")),
    "ping": lambda raw: Ping(),
}


def _wav(raw: dict[str, Any]) -> bytes:
    audio_b64 = _str(raw, "audio_b64")
    try:
        wav = base64.b64decode(audio_b64.encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError):
        raise ValueError("audio_b64 is not base64") from None
    if not wav.startswith(_WAV_MAGIC):
        raise ValueError("audio is not a RIFF/WAV file")
    return wav


def parse_host_line(line: str | bytes) -> HostWireMessage | Unknown:
    """Parse one line from the host. Never raises: the simulated pen uses this to judge the hub."""
    raw = _decode(line, _HOST_PARSERS)
    if isinstance(raw, Unknown):
        return raw
    msg_type = raw["type"]
    try:
        return _HOST_PARSERS[msg_type](raw)
    except ValueError as exc:
        return Unknown(type=msg_type, reason=str(exc))


# ---------------------------------------------------------------- speech text

_SENTENCE_END = re.compile(r"[。！？；!?;\n]")


def split_for_speech(text: str, max_chars: int = PEN_SPEECH_MAX_CHARS) -> list[str]:
    """Cut text into pieces the pen will not truncate, breaking after sentence enders.

    Joining the pieces reproduces the text apart from whitespace.
    """
    chunks: list[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current.strip():
            chunks.append(current.strip())
        current = ""

    for sentence in _sentences(text):
        if len(sentence) > max_chars:
            flush()
            chunks.extend(
                piece
                for i in range(0, len(sentence), max_chars)
                if (piece := sentence[i : i + max_chars].strip())
            )
            continue
        if len(current) + len(sentence) > max_chars:
            flush()
        current += sentence
    flush()
    return chunks


def _sentences(text: str) -> list[str]:
    """Split after each sentence ender, keeping the ender with its sentence."""
    out: list[str] = []
    start = 0
    for match in _SENTENCE_END.finditer(text):
        out.append(text[start : match.end()])
        start = match.end()
    if start < len(text):
        out.append(text[start:])
    return out
