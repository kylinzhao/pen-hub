"""When a caller passes no recogniser, the hub builds the default one from the settings."""

import pytest

from pen_hub.app import Hub
from pen_hub.config import Settings
from pen_hub.contracts import wand
from sim.fake_asr import FakeASR, wav_for
from sim.pen_sim import PenSim


async def test_a_hub_started_with_no_asr_uses_the_default_one(monkeypatch, tmp_path):
    fake = FakeASR()
    monkeypatch.setattr("pen_hub.app._default_asr", lambda settings: fake)
    settings = Settings(
        bind_host="127.0.0.1",
        tcp_port=0,
        discovery_udp_port=0,
        http_port=0,
        memos_path=str(tmp_path / "memos.jsonl"),
    )

    hub = await Hub.start(settings)
    pen = PenSim()
    try:
        target = await pen.discover(port=hub.discovery_port)
        assert target is not None, "the hub did not answer discovery"
        await pen.connect(*target)
        await pen.wait_for(lambda m: isinstance(m, wand.State))
        await pen.say(wav_for("明天买牛奶"), mode="code_input")

        spoken = await pen.wait_for(lambda m: isinstance(m, wand.TtsSpeak))
        assert spoken.text == "记下了：明天买牛奶"
    finally:
        await pen.close()
        await hub.stop()


async def test_the_default_builder_passes_the_settings_through(tmp_path):
    from pen_hub.app import _default_asr

    with pytest.raises(FileNotFoundError) as raised:
        # This directory has no model files, and the error names the directory
        # the settings chose, not the default one. What a built adapter hears
        # is tests/test_sensevoice.py's job.
        _default_asr(Settings(asr_model_dir=str(tmp_path)))

    assert str(tmp_path) in str(raised.value)
