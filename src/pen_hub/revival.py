"""The revival gateway: upstream's Sogou server, with Hermes, the hub's recogniser
and this Mac's speech behind it.

Importing this module loads vendor/sogou-revival/sogou_revival_server.py and
rebinds in it what has to change. That file is never edited
(vendor/sogou-revival/UPSTREAM.md). Each function here names the upstream
function and the lines it replaces. Everything else is upstream's: the routes
(create_revival_app, lines 929-1278), the streaming ASR state machine
(1082-1226) and the listeners (serve_multi_ports, 1292-1335).

Start it with `python -m pen_hub.revival`. `settings` is what every rebound
function reads, so a test sets it before it builds the app.
"""

from __future__ import annotations

import importlib.util
import logging
import sys
import threading
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any

import numpy as np

from pen_hub.config import Settings

if TYPE_CHECKING:
    from pen_hub.sensevoice import SenseVoiceAsr

log = logging.getLogger(__name__)

VENDOR = Path(__file__).resolve().parents[2] / "vendor" / "sogou-revival"

settings: Settings = Settings()


def _vendored(name: str) -> ModuleType:
    """Load one vendored file under the name upstream imports it by."""
    spec = importlib.util.spec_from_file_location(name, VENDOR / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"{VENDOR / name}.py is missing")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# generate_certs comes first: the server imports it by name (line 57).
generate_certs = _vendored("generate_certs")
upstream = _vendored("sogou_revival_server")

# What SenseVoiceSmall hears (upstream line 276). Every other language the
# stock app offers goes to faster-whisper.
SENSEVOICE_LANGUAGES = frozenset({"zh", "en", "ja", "ko", "yue"})

# A woman's voice for Chinese. Upstream's default is zh-CN-XiaoyiNeural (line 149).
ZH_VOICE = "zh-CN-XiaoxiaoNeural"


def load_runtime_settings() -> dict[str, Any]:
    """Replaces load_runtime_settings (sogou_revival_server.py:141-172), which read
    OPENAI_* and GEMINI_* from the environment and then host-bridge/config.json.
    Only /health (945-955) and pick_edge_voice read it now, so it holds the same
    keys as upstream's and fills them from Settings."""
    return {
        "gemini_api_key": "",
        "gemini_model": "",
        "openai_api_key": settings.hermes_api_key,
        "openai_base_url": settings.hermes_base_url,
        "openai_model": settings.hermes_model,
        "edge_tts_voice": ZH_VOICE,
        "ffmpeg_path": settings.ffmpeg_path,
    }


def make_certs(extra_ips: list[str] | None = None, *, force: bool = False) -> dict[str, Any]:
    """The vendored generator (generate_certs.py:97-278) writing into
    settings.revival_certs_dir. Replaces its constant CERTS_DIR
    (generate_certs.py:27), a `certs` directory inside upstream's tree, which is
    never written to here. A relative path resolves against the working
    directory, like asr_model_dir."""
    generate_certs.CERTS_DIR = Path(settings.revival_certs_dir)
    return generate_certs.ensure_certs(force=force, extra_ips=extra_ips)


class RevivalASREngine:
    """Replaces RevivalASREngine (sogou_revival_server.py:202-352).

    Upstream loaded its own SenseVoice from host-bridge/models/sensevoice, fell
    through to faster-whisper whenever that model was missing or heard nothing,
    and offered the audio to Gemini last. This engine hears zh, en, ja, ko and
    yue with the hub's recogniser, so the gateway uses the same model directory
    and the same rule for a clip with no speech (pen_hub.sensevoice). Every
    other language goes to faster-whisper. That model loads the first time such
    a language arrives and never at startup: it is downloaded then, and
    upstream's warmup did that behind a comment saying it would not (236-244).
    """

    def __init__(self) -> None:
        self.backend_name = "uninitialized"
        self._sensevoice: SenseVoiceAsr | None = None
        self._whisper_model: Any = None
        # Two locks for two loads, so that a Chinese clip never queues behind a
        # whisper download. The recogniser keeps its own lock for its decodes.
        self._loading_sensevoice = threading.Lock()
        self._loading_whisper = threading.Lock()

    def warmup(self) -> str:
        """Load SenseVoice, once. The app's lifespan calls it in a thread (934)."""
        with self._loading_sensevoice:
            if self.backend_name == "uninitialized":
                try:
                    from pen_hub.sensevoice import SenseVoiceAsr

                    self._sensevoice = SenseVoiceAsr.from_settings(settings)
                    self.backend_name = "sensevoice"
                except Exception:
                    log.warning("the gateway has no speech recogniser", exc_info=True)
                    self.backend_name = "none"
            return self.backend_name

    def transcribe_pcm16le(
        self, pcm_bytes: bytes, sample_rate: int = 16000, language_code: str = "zh-cmn-Hans-CN"
    ) -> str:
        pcm = _at_16k(pcm_bytes[: len(pcm_bytes) & ~1], sample_rate)
        if len(pcm) < 640:
            return ""
        language = upstream.sogou_lang_to_short(language_code)
        if language in SENSEVOICE_LANGUAGES:
            self.warmup()
            if self._sensevoice is not None:
                wav = upstream.pcm16le_to_wav_bytes(pcm)
                return self._sensevoice.transcribe_blocking(wav)
        try:
            segments, _ = self._whisper().transcribe(
                np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0,
                language=language,
                beam_size=2,
                vad_filter=True,
            )
            return "".join(segment.text for segment in segments).strip()
        except Exception:
            log.warning("faster-whisper heard nothing in %s", language, exc_info=True)
            return ""

    def _whisper(self) -> Any:
        with self._loading_whisper:
            if self._whisper_model is None:
                from faster_whisper import WhisperModel

                self._whisper_model = WhisperModel(
                    settings.whisper_model, device="cpu", compute_type="int8"
                )
            return self._whisper_model


def _at_16k(pcm: bytes, sample_rate: int) -> bytes:
    """The clip as 16 kHz S16 LE, the rate both models take. The stock app sends
    16 kHz (PROTOCOL_REPORT.md section 4.3). A client that names another rate
    is resampled the way upstream resampled for faster-whisper (294-300)."""
    if sample_rate == 16000:
        return pcm
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float64)
    count = max(1, round(len(samples) * 16000 / sample_rate))
    resampled = np.interp(np.linspace(0, len(samples) - 1, count), np.arange(len(samples)), samples)
    return np.round(resampled).astype("<i2").tobytes()


# The rebinding. Each name is what upstream's own code calls from here on.
upstream.load_runtime_settings = load_runtime_settings
upstream.RevivalASREngine = RevivalASREngine
