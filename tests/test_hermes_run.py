"""scripts/hermes_run.py: what an agent brings back from the server is checked, never trusted."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.hermes_run import judge, load_key, unwrap, wrap

pytestmark = pytest.mark.skipif(shutil.which("shasum") is None, reason="the envelope needs shasum")


def as_saved(text: str, tmp_path: Path) -> str:
    """What the envelope prints when the file that ran holds exactly this text."""
    path = tmp_path / "sent.sh"
    path.write_text(text, encoding="utf-8", newline="\n")
    return subprocess.run(["bash", str(path)], capture_output=True, text=True, check=False).stdout


def test_unchanged_on_the_way_there_and_back_is_verified(tmp_path):
    script = "echo hello; echo err >&2; printf '第三行\\n'; false\n"

    verdict = judge(as_saved(wrap(script), tmp_path))

    assert (verdict.state, verdict.rc, verdict.text) == ("VERIFIED", 1, "hello\nerr\n第三行")


def test_trailing_blank_lines_are_dropped_before_hashing(tmp_path):
    verdict = judge(as_saved(wrap("printf 'abc\\n\\n\\n'\n"), tmp_path))

    assert (verdict.state, verdict.text) == ("VERIFIED", "abc")


def test_no_output_at_all_is_a_verified_empty_report(tmp_path):
    verdict = judge(as_saved(wrap("true\n"), tmp_path))

    assert (verdict.state, verdict.rc, verdict.text) == ("VERIFIED", 0, "")


def test_blanks_rewritten_on_the_way_back_still_verify(tmp_path):
    answer = as_saved(wrap("printf 'a\\t\\tb   c \\n\\n   indented   line\\n'\n"), tmp_path)
    relayed = answer.replace("a b c", "a  b\t c").replace("indented line", "  indented line ")

    assert judge(relayed).state == "VERIFIED"


def test_one_space_turned_into_a_letter_on_the_way_back_is_altered(tmp_path):
    answer = as_saved(wrap("printf 'a\\t\\tb\\n'\n"), tmp_path)

    assert judge(answer.replace("a b", "axb")).state == "ALTERED"


def test_the_script_rewritten_before_it_ran_refuses_to_run(tmp_path):
    saved = wrap("echo the secret work was done\n").replace("secret work", "something else")

    answer = as_saved(saved, tmp_path)

    assert judge(answer).state == "ALTERED"
    assert "something else" not in answer


def test_one_blank_line_added_by_the_agent_refuses_to_run(tmp_path):
    lines = wrap("echo hello\n").split("\n")
    lines.insert(9, "")

    assert judge(as_saved("\n".join(lines), tmp_path)).state == "ALTERED"


def test_run_without_being_saved_to_a_file_is_not_run():
    ran_inline = subprocess.run(
        ["bash", "-c", wrap("echo hello\n")], capture_output=True, text=True, check=False
    )

    assert judge(ran_inline.stdout).state == "NOT RUN"
    assert "hello" not in ran_inline.stdout


def test_output_cut_short_on_the_way_back_is_not_run(tmp_path):
    answer = as_saved(wrap("seq 1 40\n"), tmp_path)

    verdict = judge(answer[: answer.index("20")] + " ...")

    assert verdict.state == "NOT RUN"
    assert verdict.note.startswith("the report is cut off")


def test_output_rewritten_on_the_way_back_is_altered(tmp_path):
    answer = as_saved(wrap("echo one\n"), tmp_path)

    verdict = judge(answer.replace("one", "neo"))

    assert (verdict.state, verdict.text) == ("ALTERED", "neo")


def test_an_answer_without_sentinels_is_not_run():
    assert judge("SCRIPT FAILED: the terminal tool is disabled").state == "NOT RUN"


def test_a_markdown_fence_and_chatter_around_the_report_still_verify(tmp_path):
    answer = as_saved(wrap("echo one\n"), tmp_path)
    fenced = f"运行结果：\n```bash\n{answer}```\n以上是脚本的完整输出。"

    assert judge(fenced).state == "VERIFIED"
    assert judge(f"~~~\n{answer}~~~").state == "VERIFIED"


def test_the_envelope_gives_the_script_back_and_hashes_only_itself():
    script = 'echo "quote 串 and $variable"\ncd /\npwd\n'

    wrapped = wrap(script)

    assert unwrap(wrapped) == script
    assert unwrap(wrap("date")) == "date\n"
    assert wrapped.count("__SELF_SHA__=") == 2


def test_a_script_without_a_final_newline_is_wrapped_the_same_as_with_it():
    assert wrap("date") == wrap("date\n")


def test_two_envelopes_of_one_script_are_identical():
    assert wrap("date\n") == wrap("date\n")


def test_the_key_comes_from_the_named_file_and_is_never_echoed(tmp_path, capsys):
    key_file = tmp_path / "key.txt"
    key_file.write_text("小思 API access\nAPI密钥：sk-test-1234\n", encoding="utf-8")

    assert load_key({"PEN_HUB_HERMES_KEY_FILE": str(key_file)}) == "sk-test-1234"
    assert load_key({"HERMES_API_KEY": " from-env "}) == "from-env"
    assert capsys.readouterr().out == ""


def test_no_key_anywhere_is_a_clear_stop_that_names_no_key(tmp_path, capsys):
    with pytest.raises(SystemExit, match="no Hermes key"):
        load_key({"PEN_HUB_HERMES_KEY_FILE": str(tmp_path / "missing.txt")})
    with pytest.raises(SystemExit, match="no Hermes key"):
        load_key({"PEN_HUB_HERMES_KEY_FILE": str(tmp_path / "no-line.txt")})

    assert capsys.readouterr().out == ""
