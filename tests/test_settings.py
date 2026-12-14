"""The answer a child hears, the time a turn may take and how long a photo is waited for
are settings, like every other field."""

from pen_hub.config import Settings, settings_from_env


def test_an_answer_is_capped_at_200_characters_and_a_turn_at_28_seconds_by_default():
    settings = Settings()

    assert settings.answer_max_chars == 200
    assert settings.turn_budget_s == 28.0


def test_a_photo_is_waited_for_12_seconds_and_cut_at_the_pens_own_140_characters_by_default():
    settings = Settings()

    assert (settings.capture_wait_s, settings.capture_timeout_s) == (30, 12)
    assert settings.capture_max_chars == 140


def test_the_answer_settings_come_from_the_environment_by_their_type():
    settings = settings_from_env(
        {
            "PEN_HUB_ANSWER_MAX_CHARS": "60",
            "PEN_HUB_ANSWER_PROMPT": "你是测试用的大脑。",
            "PEN_HUB_TURN_BUDGET_S": "12.5",
        }
    )

    assert settings.answer_max_chars == 60
    assert settings.answer_prompt == "你是测试用的大脑。"
    assert settings.turn_budget_s == 12.5


def test_the_hermes_session_id_is_fixed_by_default_and_follows_the_environment():
    assert Settings().hermes_session_id == "pen-hub:main"

    named = settings_from_env({"PEN_HUB_HERMES_SESSION_ID": "pen-hub:child"})
    emptied = settings_from_env({"PEN_HUB_HERMES_SESSION_ID": ""})

    assert (named.hermes_session_id, emptied.hermes_session_id) == ("pen-hub:child", "")


def test_the_capture_settings_come_from_the_environment():
    settings = settings_from_env(
        {
            "PEN_HUB_CAPTURE_WAIT_S": "5",
            "PEN_HUB_CAPTURE_TIMEOUT_S": "2",
            "PEN_HUB_CAPTURE_MAX_CHARS": "60",
        }
    )

    assert (settings.capture_wait_s, settings.capture_timeout_s) == (5, 2)
    assert settings.capture_max_chars == 60


def test_the_fallback_is_disabled_by_default_with_glm_model_and_12s_failover():
    settings = Settings()

    assert settings.fallback_base_url == ""
    assert settings.fallback_api_key == ""
    assert settings.fallback_model == "glm-4.5-air"
    assert settings.fallback_after_s == 12.0


def test_the_fallback_settings_come_from_the_environment_by_their_type():
    settings = settings_from_env(
        {
            "PEN_HUB_FALLBACK_BASE_URL": "http://127.0.0.1:9000",
            "PEN_HUB_FALLBACK_API_KEY": "fake-key-for-test",
            "PEN_HUB_FALLBACK_MODEL": "glm-4.5-flash",
            "PEN_HUB_FALLBACK_AFTER_S": "6.5",
        }
    )

    assert settings.fallback_base_url == "http://127.0.0.1:9000"
    assert settings.fallback_api_key == "fake-key-for-test"
    assert settings.fallback_model == "glm-4.5-flash"
    assert settings.fallback_after_s == 6.5
