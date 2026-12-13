"""python -m pen_hub.owner_hash: the passphrase goes in unseen, and its hash comes out."""

import subprocess
import sys

import pytest

from pen_hub.owner import verifies

PASSPHRASE = "蓝色的房子"


def run(typed: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run the command with `typed` on its stdin and no terminal of its own, so that it
    reads the pipe and never a person's keyboard."""
    return subprocess.run(
        [sys.executable, "-m", "pen_hub.owner_hash", *arguments],
        input=typed,
        capture_output=True,
        text=True,
        start_new_session=True,
        timeout=60,
        check=False,
    )


def test_the_typed_passphrase_comes_out_as_its_hash():
    done = run(f"{PASSPHRASE}\n{PASSPHRASE}\n")

    assert done.returncode == 0, done.stderr
    [line] = done.stdout.splitlines()
    assert verifies(line, PASSPHRASE)
    assert PASSPHRASE not in done.stdout + done.stderr, "the passphrase is echoed nowhere"


def test_the_passphrase_is_never_taken_as_an_argument():
    done = run(f"{PASSPHRASE}\n{PASSPHRASE}\n", PASSPHRASE)

    assert done.returncode == 2
    assert done.stdout == ""
    assert PASSPHRASE not in done.stdout + done.stderr


@pytest.mark.parametrize(
    "typed",
    ["one\ntwo\n", "\n\n", "   \n   \n", f"{PASSPHRASE}\n"],
    ids=["two-different-entries", "empty", "blank", "one-entry-then-end"],
)
def test_what_does_not_make_a_hash_prints_none(typed):
    done = run(typed)

    assert done.returncode == 1
    assert done.stdout == ""
