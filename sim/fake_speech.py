"""Doubles for the two speech libraries that reach the internet when they are real.

edge-tts talks to Microsoft's speech service. faster-whisper downloads its model
from Hugging Face the first time one is named. Installed in `sys.modules` in
their place, they let the gateway's own code run unchanged while the checks stay
offline. SenseVoice is local and is never replaced: the checks that need it load
the real model.

The gateway imports both by name inside the function that uses them, so
swapping the object in `sys.modules` is all it takes. `fake_speech` in
tests/revival_rig.py does that for one test.
"""

from __future__ import annotations

from types import ModuleType, SimpleNamespace
from typing import Any


class FakeEdgeTts(ModuleType):
    """Answers every request with `audio`, after noting the voice it was asked for."""

    def __init__(self) -> None:
        super().__init__("edge_tts")
        self.audio = b"ID3" + b"edge-tts audio" * 12
        self.down = False
        self.asked: list[dict[str, Any]] = []

        edge = self

        class Communicate:
            def __init__(self, *, text: str, voice: str, rate: str) -> None:
                edge.asked.append({"text": text, "voice": voice, "rate": rate})

            async def stream(self):
                if edge.down:
                    raise OSError("the speech service is unreachable")
                yield {"type": "audio", "data": edge.audio}

        self.Communicate = Communicate


class FakeFasterWhisper(ModuleType):
    """Answers a clip in a language with `says[language]`, after noting the model."""

    def __init__(self) -> None:
        super().__init__("faster_whisper")
        self.says: dict[str, str] = {}
        self.loaded: list[tuple[str, str, str]] = []
        self.asked: list[str] = []
        whisper = self

        class WhisperModel:
            def __init__(self, name: str, *, device: str, compute_type: str) -> None:
                whisper.loaded.append((name, device, compute_type))

            def transcribe(self, samples: Any, *, language: str, **_options: Any):
                whisper.asked.append(language)
                text = whisper.says.get(language, "")
                return iter([SimpleNamespace(text=f" {text} ")]), None

        self.WhisperModel = WhisperModel
