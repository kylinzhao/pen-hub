"""The real recogniser: built from the settings, and what it hears in the fixtures."""

from pathlib import Path

import pytest

from pen_hub.config import Settings
from pen_hub.sensevoice import MODEL_FILE, TOKENS_FILE, SenseVoiceAsr

MODEL_DIR = Path("models/sensevoice")
MODEL_PRESENT = (MODEL_DIR / MODEL_FILE).is_file() and (MODEL_DIR / TOKENS_FILE).is_file()
FIXTURES = Path(__file__).resolve().parent / "fixtures/asr"


def test_a_missing_model_directory_is_named_in_the_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(FileNotFoundError, match="PEN_HUB_ASR_MODEL_DIR"):
        SenseVoiceAsr.from_settings(Settings(asr_model_dir="nowhere"))


@pytest.mark.skipif(
    not MODEL_PRESENT, reason="the SenseVoice model is not fetched; run scripts/fetch_sensevoice.py"
)
async def test_the_real_model_transcribes_the_fixtures():
    # Tingting (macOS voice) spoke each clip: 现在几点, 明天买牛奶,
    # 恐龙为什么会灭绝. One model load, three decodes through the adapter.
    asr = SenseVoiceAsr.from_settings(Settings())
    cases = [
        ("shiji_dian.wav", "现在几点"),
        ("mingtian_mai_niunai.wav", "明天买牛奶"),
        ("konglong_weishenme_miejue.wav", "恐龙为什么会灭绝"),
    ]

    for name, expected in cases:
        wav = (FIXTURES / name).read_bytes()

        heard = await asr.transcribe(wav)

        assert heard == expected, f"{name}: heard {heard!r}, expected {expected!r}"
