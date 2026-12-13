"""The answer a child hears and the time a turn may take are settings, like every other field."""

from pen_hub.config import Settings, settings_from_env


def test_an_answer_is_capped_at_80_characters_and_a_turn_at_28_seconds_by_default():
    settings = Settings()

    assert settings.answer_max_chars == 80
    assert settings.turn_budget_s == 28.0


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
