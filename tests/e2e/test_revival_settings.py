"""The gateway's settings work like the hub's: a default in config.py, and a
PEN_HUB_<FIELD> variable over each one."""

import json

import pytest

from pen_hub.config import Settings, settings_from_env


async def test_the_ports_the_timeout_and_the_rest_have_these_defaults():
    settings = Settings()

    assert (
        settings.revival_http_port,
        settings.revival_https_port,
        settings.revival_companion_http_port,
        settings.revival_companion_https_port,
    ) == (80, 443, 8780, 8783)
    assert settings.translate_timeout_s == 15.0
    assert settings.whisper_model == "base"
    assert settings.ffmpeg_path == "ffmpeg"
    assert settings.revival_certs_dir == "data/revival-certs"
    assert settings.revival_fail_texts["zh"] == "家里的大脑现在没有回应，请稍后再问一次。"
    assert sorted(settings.revival_fail_texts) == ["en", "fr", "ja", "zh"]


async def test_each_one_comes_from_the_environment_by_its_type():
    texts = {"zh": "大脑没回应。", "en": "No answer.", "ko": "대답이 없어요."}
    settings = settings_from_env(
        {
            "PEN_HUB_REVIVAL_HTTP_PORT": "180",
            "PEN_HUB_REVIVAL_HTTPS_PORT": "1443",
            "PEN_HUB_REVIVAL_COMPANION_HTTP_PORT": "18780",
            "PEN_HUB_REVIVAL_COMPANION_HTTPS_PORT": "18783",
            "PEN_HUB_TRANSLATE_TIMEOUT_S": "9.5",
            "PEN_HUB_WHISPER_MODEL": "small",
            "PEN_HUB_FFMPEG_PATH": "/opt/homebrew/bin/ffmpeg",
            "PEN_HUB_REVIVAL_CERTS_DIR": "/etc/pen-hub/certs",
            "PEN_HUB_REVIVAL_FAIL_TEXTS": json.dumps(texts, ensure_ascii=False),
        }
    )

    assert settings.revival_http_port == 180
    assert settings.revival_https_port == 1443
    assert settings.revival_companion_http_port == 18780
    assert settings.revival_companion_https_port == 18783
    assert settings.translate_timeout_s == 9.5
    assert settings.whisper_model == "small"
    assert settings.ffmpeg_path == "/opt/homebrew/bin/ffmpeg"
    assert settings.revival_certs_dir == "/etc/pen-hub/certs"
    assert settings.revival_fail_texts == texts


@pytest.mark.parametrize(
    "texts",
    [
        '{"fr": "Pas de reponse."}',
        '{"zh": "大脑没回应。", "en": 7}',
        '["大脑没回应。"]',
        "not json",
    ],
)
def test_failure_sentences_that_cannot_be_looked_up_are_refused(texts):
    with pytest.raises(ValueError, match="en and zh"):
        settings_from_env({"PEN_HUB_REVIVAL_FAIL_TEXTS": texts})
