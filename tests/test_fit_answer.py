"""What the pen says of an agent's reply: words a child can hear, never more than the cap."""

from pen_hub.turns import fit_answer


def test_a_reply_that_fits_is_unchanged():
    assert fit_answer("现在是中午十二点。", 80) == "现在是中午十二点。"


def test_markdown_marks_are_removed():
    assert fit_answer("**恐龙灭绝**是因为`陨石`撞击。", 80) == "恐龙灭绝是因为陨石撞击。"


def test_headings_bullets_and_quotes_leave_only_their_words():
    reply = "# 恐龙灭绝\n\n> 原因有这些：\n\n- 陨石撞击\n- 火山喷发"

    assert fit_answer(reply, 80) == "恐龙灭绝 原因有这些： 陨石撞击 火山喷发"


def test_a_link_keeps_its_words_and_a_bare_address_goes():
    assert fit_answer("详见[百科](https://example.com/dinosaur)。", 80) == "详见百科。"
    assert fit_answer("详见 https://example.com/dinosaur 。", 80) == "详见 。"


def test_a_code_fence_goes_and_the_code_stays():
    assert fit_answer("运行 ```python\nprint(1)\n``` 就行。", 80) == "运行 print(1) 就行。"
    assert fit_answer("结果是 ``12`` 。", 80) == "结果是 12 。"


def test_emoji_go_and_the_symbols_a_sum_needs_stay():
    assert fit_answer("启禀陛下，臣在此候命！✅", 80) == "启禀陛下，臣在此候命！"
    assert (
        fit_answer("好的👍🏽，3 × 4 = 12，水在 100 ℃ 开。", 80)
        == "好的，3 × 4 = 12，水在 100 ℃ 开。"
    )


def test_a_range_keeps_its_tilde_and_an_arrow_keeps_its_direction():
    reply = "气温 5~12 度，水 → 水蒸气。~~旧说法~~"

    assert fit_answer(reply, 80) == "气温 5~12 度，水 → 水蒸气。旧说法"


def test_whitespace_is_collapsed():
    reply = "  你好呀。 \n\n\n 今天  天气   不错。\t"

    assert fit_answer(reply, 80) == "你好呀。 今天 天气 不错。"


def test_a_long_reply_is_cut_after_the_last_ender_inside_the_cap():
    assert fit_answer("这是一句很长的话。" * 10, 80) == "这是一句很长的话。" * 8


def test_an_ender_on_the_cap_s_last_place_counts_as_inside():
    assert fit_answer("一二三四五。六七八九十。", 12) == "一二三四五。六七八九十。"
    assert fit_answer("一二三四五。六七八九十。", 11) == "一二三四五。"


def test_with_no_ender_inside_the_cap_the_reply_is_cut_at_the_cap():
    assert fit_answer("字" * 100, 80) == "字" * 80


def test_a_line_break_ends_a_sentence_for_the_cut():
    assert fit_answer("第一行没有句号\n第二行也没有", 10) == "第一行没有句号"


def test_a_reply_of_marks_alone_leaves_nothing_to_say():
    assert fit_answer("**✅**", 80) == ""
