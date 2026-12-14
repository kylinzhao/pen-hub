"""问百科 asks Hermes and nothing else. R3 on the stock app's side, and R9.

Measured through upstream's gateway on the home Hermes
(docs/research/first-build-session.md, section 2): three of six questions hit
the 10 s limit and the pen showed a built-in old answer. "今天天气怎么样" got
hard-coded weather, and "为什么会下雨" was classed as weather and got it too.
"""

import time

import pytest

from tests.revival_rig import Gateway, closed_port

FAILURE = "家里的大脑现在没有回应，请稍后再问一次。"

# Each question upstream answered without asking the LLM. The second item says what answered it.
ANSWERED_WITHOUT_HERMES = [
    ("今天天气怎么样", "天气问题：wttr.in，或者一张写死的天气卡"),
    ("为什么会下雨", "带“下雨”两个字，被归成天气问题"),
    ("现在几点了", "本机时钟"),
    ("125乘以8等于多少", "本地算术"),
    ("背一首静夜思", "内置古诗"),
    ("为什么天空是蓝色的", "内置百科"),
    ("你是谁", "写死的自我介绍"),
]


async def test_every_question_reaches_hermes_and_the_pen_gets_its_answer():
    async with Gateway() as gateway:
        for question, _ in ANSWERED_WITHOUT_HERMES:
            gateway.hermes.rules.append((question, f"Hermes 回答：{question}。"))
        for question, _ in ANSWERED_WITHOUT_HERMES:
            data = await gateway.ask(question)

            assert data["query_text"] == question
            assert data["answer"]["answer_text"] == f"Hermes 回答：{question}。"
            assert len(data["answer"]["answer_text"]) <= 200

        asked = [request["messages"][-1]["content"] for request in gateway.hermes.requests]
        assert asked == [question for question, _ in ANSWERED_WITHOUT_HERMES]


@pytest.mark.parametrize("how", ["form", "json"])
async def test_a_question_arrives_by_form_and_by_json_too(how):
    async with Gateway() as gateway:
        gateway.hermes.rules.append(("恐龙为什么会灭绝", "陨石撞击了地球。"))

        data = await gateway.ask("恐龙为什么会灭绝", how)

    assert data["answer"]["answer_text"] == "陨石撞击了地球。"


async def test_a_long_answer_is_cut_to_200_characters_after_a_sentence():
    reply = "**恐龙灭绝**🦕的原因有很多。科学家还在研究。" + "证据越来越多。" * 35
    async with Gateway() as gateway:
        gateway.hermes.default_answer = reply

        data = await gateway.ask("恐龙为什么会灭绝")

    answer = data["answer"]["answer_text"]
    assert answer == "恐龙灭绝的原因有很多。科学家还在研究。" + "证据越来越多。" * 25
    assert len(answer) <= 200


async def test_hermes_receives_answer_prompt_as_the_system_prompt():
    async with Gateway(answer_prompt="你是测试用的大脑。") as gateway:
        await gateway.ask("你好")

    assert gateway.hermes.requests == [
        {
            "model": "hermes-fake",
            "messages": [
                {"role": "system", "content": "你是测试用的大脑。"},
                {"role": "user", "content": "你好"},
            ],
        }
    ]


async def test_a_down_hermes_answers_one_failure_sentence_and_the_next_question_works():
    async with Gateway() as gateway:
        gateway.hermes.mode = "error"

        data = await gateway.ask("现在几点")

        assert data["answer"]["answer_text"] == FAILURE

        gateway.hermes.mode = "ok"
        gateway.hermes.rules.append(("几点", "现在是中午十二点。"))
        data = await gateway.ask("现在几点")

    assert data["answer"]["answer_text"] == "现在是中午十二点。"


async def test_a_hermes_that_refuses_the_connection_answers_the_failure_sentence():
    async with Gateway(hermes_base_url=f"http://127.0.0.1:{closed_port()}/v1") as gateway:
        data = await gateway.ask("现在几点")

    assert data["answer"]["answer_text"] == FAILURE


async def test_an_answer_with_nothing_to_say_is_a_failure_too():
    async with Gateway() as gateway:
        gateway.hermes.default_answer = "###"

        data = await gateway.ask("讲点东西")

    assert data["answer"]["answer_text"] == FAILURE


async def test_a_slow_hermes_is_given_up_on_at_the_timeout():
    budget_s = 1.0
    async with Gateway(turn_budget_s=budget_s) as gateway:
        gateway.hermes.think_s = 5.0

        started = time.monotonic()
        data = await gateway.ask("恐龙为什么会灭绝")
        waited = time.monotonic() - started

    assert data["answer"]["answer_text"] == FAILURE
    assert budget_s <= waited < budget_s + 1.0, f"waited {waited:.2f} s"


async def test_the_failure_sentence_is_still_read_aloud():
    async with Gateway() as gateway:
        gateway.hermes.mode = "error"
        answer = (await gateway.ask("现在几点"))["answer"]["answer_text"]

        speech = await gateway.speak(answer, "zh-cmn-Hans-CN")

    assert answer == FAILURE
    assert speech == gateway.speech.edge.audio


@pytest.mark.parametrize("method", ["GET", "POST"])
async def test_the_gateway_leaves_the_pen_s_clock_alone(method):
    async with Gateway() as gateway:
        response = await gateway.http.request(
            method, "/free/common/time", headers={"Host": "tr.teemo.cn"}
        )
        sibling = await gateway.http.post(
            "/free/common/pingAnother", headers={"Host": "tr.teemo.cn"}
        )

    assert response.status_code == 404
    assert sibling.json() == {"code": 200, "msg": "success", "data": True}
