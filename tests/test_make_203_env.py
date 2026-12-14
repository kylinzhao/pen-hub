"""scripts/make_203_env.sh keeps and merges PEN_HUB_FALLBACK_* without echoing secrets."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

from pen_hub.config import settings_from_env

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "make_203_env.sh"


def run_make_env(out: Path, key_file: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PEN_HUB_HERMES_KEY_FILE": str(key_file)}
    return subprocess.run(
        ["bash", str(SCRIPT), str(out)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )


def shell_env(env_file: Path) -> dict[str, str]:
    """Read an env file the same way deploy/203/run-service.sh sources it."""
    result = subprocess.run(
        ["sh", "-c", 'set -a; . "$1"; env -0', "sh", str(env_file)],
        capture_output=True,
        check=True,
    )
    pairs: dict[str, str] = {}
    for entry in result.stdout.decode("utf-8").split("\0"):
        if "=" in entry:
            name, _, value = entry.partition("=")
            pairs[name] = value
    return pairs


def fallback_lines(env_file: Path) -> dict[str, str]:
    """The PEN_HUB_FALLBACK_* lines of a file, name to whole line, in file order."""
    lines = [
        line
        for line in env_file.read_text(encoding="utf-8").splitlines()
        if line.startswith("PEN_HUB_FALLBACK_")
    ]
    return {line.split("=", 1)[0]: line for line in lines}


def test_rerun_preserves_existing_fallback_lines_and_never_prints_keys(tmp_path):
    hermes_secret = "hermes-fake-secret-value-123"
    fallback_secret = "fallback-fake-secret-value-456"
    key_file = tmp_path / "hermes-key.txt"
    key_file.write_text(f"API密钥: {hermes_secret}\n", encoding="utf-8")
    out = tmp_path / "out" / "env"

    first = run_make_env(out, key_file)
    assert hermes_secret not in first.stdout + first.stderr
    assert fallback_lines(out) == {}

    # The operator adds the owner hash and the fallback lines to OUT by hand.
    with out.open("a", encoding="utf-8") as handle:
        handle.write("PEN_HUB_OWNER_PASSWORD_HASH='scrypt$1024$8$1$aa$bb'\n")
        handle.write("PEN_HUB_FALLBACK_BASE_URL=http://127.0.0.1:9001\n")
        handle.write(f"PEN_HUB_FALLBACK_API_KEY={fallback_secret}\n")
        handle.write("PEN_HUB_FALLBACK_MODEL=glm-4.5-flash\n")
        handle.write("PEN_HUB_FALLBACK_AFTER_S=9.5\n")
    before = out.read_text(encoding="utf-8")
    token_before = shell_env(out)["PEN_HUB_API_TOKEN"]

    rerun = run_make_env(out, key_file)

    output = rerun.stdout + rerun.stderr
    assert hermes_secret not in output
    assert fallback_secret not in output
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    # Line for line the same file: the token, the owner hash and every fallback line.
    assert out.read_text(encoding="utf-8") == before

    loaded = settings_from_env(shell_env(out))
    assert loaded.hermes_api_key == hermes_secret
    assert loaded.api_token == token_before
    assert loaded.owner_password_hash == "scrypt$1024$8$1$aa$bb"
    assert loaded.fallback_base_url == "http://127.0.0.1:9001"
    assert loaded.fallback_api_key == fallback_secret
    assert loaded.fallback_model == "glm-4.5-flash"
    assert loaded.fallback_after_s == 9.5


def test_a_sibling_glm_direct_env_fills_the_names_out_lacks(tmp_path):
    hermes_secret = "hermes-fake-secret-aaa"
    sibling_secret = "fallback-fake-sibling-bbb"
    key_file = tmp_path / "hermes-key.txt"
    key_file.write_text(f"API密钥：{hermes_secret}\n", encoding="utf-8")
    out_dir = tmp_path / "203"
    out_dir.mkdir()
    out = out_dir / "env"
    glm_env = out_dir / "glm-direct.env"
    glm_env.write_text(
        "# the fallback brain's credentials\n"
        "UNRELATED_SETTING=ignored\n"
        "PEN_HUB_FALLBACK_BASE_URL=https://example.test/api/anthropic\n"
        f"export PEN_HUB_FALLBACK_API_KEY={sibling_secret}\r\n",
        encoding="utf-8",
        newline="",
    )

    first = run_make_env(out, key_file)

    output = first.stdout + first.stderr
    assert hermes_secret not in output
    assert sibling_secret not in output
    assert "UNRELATED_SETTING" not in out.read_text(encoding="utf-8")
    assert fallback_lines(out) == {
        "PEN_HUB_FALLBACK_BASE_URL": "PEN_HUB_FALLBACK_BASE_URL=https://example.test/api/anthropic",
        "PEN_HUB_FALLBACK_API_KEY": f"PEN_HUB_FALLBACK_API_KEY={sibling_secret}",
    }
    # The names are echoed, without their values.
    assert "PEN_HUB_FALLBACK_API_KEY " in first.stdout
    assert "PEN_HUB_FALLBACK_BASE_URL " in first.stdout
    assert "PEN_HUB_FALLBACK_API_KEY=" not in first.stdout


def test_a_line_in_out_is_kept_over_the_sibling_s_and_a_rerun_changes_nothing(tmp_path):
    hermes_secret = "hermes-fake-secret-aaa"
    key_file = tmp_path / "hermes-key.txt"
    key_file.write_text(f"API密钥：{hermes_secret}\n", encoding="utf-8")
    out_dir = tmp_path / "203"
    out_dir.mkdir()
    out = out_dir / "env"
    glm_env = out_dir / "glm-direct.env"
    glm_env.write_text(
        "PEN_HUB_FALLBACK_BASE_URL=https://example.test/api/anthropic\n"
        "PEN_HUB_FALLBACK_API_KEY=fallback-fake-first-111\n",
        encoding="utf-8",
    )
    run_make_env(out, key_file)
    first_merge = out.read_text(encoding="utf-8")

    # The operator edits the key by hand in OUT and names a model there. The
    # sibling still holds the first key, and later gains a name OUT lacks.
    edited = out.read_text(encoding="utf-8").replace(
        "PEN_HUB_FALLBACK_API_KEY=fallback-fake-first-111",
        "PEN_HUB_FALLBACK_API_KEY=fallback-fake-edited-222",
    )
    out.write_text(edited + "PEN_HUB_FALLBACK_MODEL=glm-4.5-air\n", encoding="utf-8")
    with glm_env.open("a", encoding="utf-8") as handle:
        handle.write("PEN_HUB_FALLBACK_AFTER_S=8\n")
    run_make_env(out, key_file)
    merged = fallback_lines(out)
    assert merged == {
        "PEN_HUB_FALLBACK_BASE_URL": "PEN_HUB_FALLBACK_BASE_URL=https://example.test/api/anthropic",
        "PEN_HUB_FALLBACK_API_KEY": "PEN_HUB_FALLBACK_API_KEY=fallback-fake-edited-222",
        "PEN_HUB_FALLBACK_MODEL": "PEN_HUB_FALLBACK_MODEL=glm-4.5-air",
        "PEN_HUB_FALLBACK_AFTER_S": "PEN_HUB_FALLBACK_AFTER_S=8",
    }

    # Once merged, OUT no longer needs the sibling, and a rerun changes nothing.
    glm_env.unlink()
    assert out.read_text(encoding="utf-8") != first_merge  # the hand edits are still there
    run_make_env(out, key_file)
    assert fallback_lines(out) == merged
    loaded = settings_from_env(shell_env(out))
    assert loaded.fallback_api_key == "fallback-fake-edited-222"
    assert loaded.fallback_after_s == 8.0
