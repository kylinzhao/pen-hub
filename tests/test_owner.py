"""The passphrase's hash: its form, and what it lets through."""

import re

import pytest

from pen_hub.owner import hash_passphrase, verifies

PASSPHRASE = "山那边有一座蓝色的房子"
A_HASH = hash_passphrase(PASSPHRASE, n=1024)


def test_a_hash_names_its_cost_and_verifies_the_passphrase_it_was_made_from():
    assert re.fullmatch(r"scrypt\$1024\$8\$1\$[0-9a-f]{32}\$[0-9a-f]{64}", A_HASH)

    assert verifies(A_HASH, PASSPHRASE)


@pytest.mark.parametrize(
    "other",
    ["", "山那边有一座蓝色的房子。", "山那边有一座红色的房子", "blue house"],
    ids=["empty", "one-more-character", "one-other-word", "the-meaning-in-english"],
)
def test_another_passphrase_does_not_verify(other):
    assert not verifies(A_HASH, other)


def test_the_case_of_a_passphrase_matters():
    mixed = hash_passphrase("Blue House", n=1024)

    assert not verifies(mixed, "blue house")
    assert verifies(mixed, "Blue House")


def test_two_hashes_of_one_passphrase_differ_and_both_verify():
    again = hash_passphrase(PASSPHRASE, n=1024)

    assert again != A_HASH, "each has a salt of its own"
    assert verifies(again, PASSPHRASE)
    assert verifies(A_HASH, PASSPHRASE)


def test_the_cost_a_hash_names_is_the_one_it_verifies_at():
    dearer = hash_passphrase(PASSPHRASE, n=2048)

    assert dearer.startswith("scrypt$2048$8$1$")
    assert verifies(dearer, PASSPHRASE)


def test_spaces_around_a_passphrase_are_not_part_of_it():
    assert verifies(A_HASH, f"  {PASSPHRASE}\n")
    assert verifies(hash_passphrase(f" {PASSPHRASE} ", n=1024), PASSPHRASE)


@pytest.mark.parametrize(
    "stored",
    [
        "",
        "   ",
        "let me in",
        "scrypt",
        "scrypt$1024$8$1$abcd",
        "scrypt$1024$8$1$abcd$",
        "scrypt$1024$8$1$zz$abcd",
        "scrypt$1024$8$1$abcd$zz",
        "scrypt$1024$8$1$abc$abcd",
        "scrypt$1000$8$1$" + "ab" * 16 + "$" + "cd" * 32,
        "scrypt$0$8$1$" + "ab" * 16 + "$" + "cd" * 32,
        "scrypt$99999999999999999999999$8$1$abcd$abcd",
        "md5$1024$8$1$abcd$abcd",
        A_HASH[:-1],
    ],
    ids=[
        "empty",
        "blank",
        "a-plain-passphrase",
        "the-scheme-alone",
        "no-digest",
        "an-empty-digest",
        "a-salt-that-is-not-hex",
        "a-digest-that-is-not-hex",
        "an-odd-salt",
        "a-cost-that-is-not-a-power-of-two",
        "no-cost",
        "a-cost-too-large-to-name",
        "another-scheme",
        "a-digest-one-character-short",
    ],
)
def test_a_stored_value_that_is_not_a_good_hash_verifies_nothing(stored):
    assert not verifies(stored, PASSPHRASE)


def test_spaces_around_the_stored_hash_are_not_part_of_it():
    assert verifies(f"{A_HASH}\n", PASSPHRASE)
