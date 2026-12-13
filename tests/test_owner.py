"""The passphrase's hash, the sessions a login opens and the bound on guessing.
The two clocks are passed in, so each rule is checked without waiting for it."""

import re

import pytest

from pen_hub.owner import Lockout, Sessions, hash_passphrase, is_a_hash, verifies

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


HOUR = 60 * 60
ADDRESS = "192.168.50.21"


def test_a_session_ends_after_twelve_hours_without_a_look():
    # Asking is a look, so each answer comes from a session of its own.
    def alive_at(moment: float) -> bool:
        sessions = Sessions()
        return sessions.holds(sessions.open(0.0), moment)

    assert alive_at(12 * HOUR - 1)
    assert not alive_at(12 * HOUR)


def test_a_look_keeps_a_session_alive_for_another_twelve_hours():
    def alive_at(moment: float) -> bool:
        sessions = Sessions()
        token = sessions.open(0.0)
        assert sessions.holds(token, 11 * HOUR)
        return sessions.holds(token, moment)

    assert alive_at(23 * HOUR - 1)
    assert not alive_at(23 * HOUR)


@pytest.mark.parametrize("nobody", ["", "made up"])
def test_a_token_nobody_was_given_holds_nothing(nobody):
    sessions = Sessions()
    sessions.open(0.0)

    assert not sessions.holds(nobody, 1.0)


def test_a_closed_session_is_over():
    sessions = Sessions()
    token = sessions.open(0.0)

    sessions.close(token)

    assert not sessions.holds(token, 1.0)


def test_two_sessions_do_not_share_a_token():
    sessions = Sessions()

    assert sessions.open(0.0) != sessions.open(0.0)


def test_logins_over_the_years_do_not_pile_up_in_memory():
    sessions = Sessions()
    for day in range(400):
        sessions.open(day * 24 * HOUR)

    assert len(sessions._last_seen) == 1


def test_nine_failures_in_a_minute_leave_the_door_open():
    lockout = Lockout()
    for second in range(9):
        lockout.failed(ADDRESS, float(second))

    assert not lockout.shut_out(ADDRESS, 9.0)


def test_ten_failures_in_a_minute_shut_the_address_out_for_a_minute():
    lockout = Lockout()
    for second in range(10):
        lockout.failed(ADDRESS, float(second))

    assert lockout.shut_out(ADDRESS, 9.0)
    assert lockout.shut_out(ADDRESS, 68.9), "the tenth failure came at 9"
    assert not lockout.shut_out(ADDRESS, 69.0)


def test_the_minute_runs_from_the_tenth_failure():
    lockout = Lockout()
    for second in range(50, 60):
        lockout.failed(ADDRESS, float(second))

    assert lockout.shut_out(ADDRESS, 118.9), "the tenth failure came at 59"
    assert not lockout.shut_out(ADDRESS, 119.0)


def test_only_the_address_that_failed_is_shut_out():
    lockout = Lockout()
    for second in range(10):
        lockout.failed(ADDRESS, float(second))

    assert not lockout.shut_out("192.168.50.22", 9.0)


def test_failures_more_than_a_minute_apart_never_add_up_to_ten():
    lockout = Lockout()
    for second in range(0, 91, 10):
        lockout.failed(ADDRESS, float(second))

    assert not lockout.shut_out(ADDRESS, 90.0)


def test_after_the_minute_the_count_starts_again():
    lockout = Lockout()
    for second in range(10):
        lockout.failed(ADDRESS, float(second))
    for second in range(70, 79):
        lockout.failed(ADDRESS, float(second))

    assert not lockout.shut_out(ADDRESS, 79.0)
    lockout.failed(ADDRESS, 80.0)
    assert lockout.shut_out(ADDRESS, 80.0)


def test_a_login_that_succeeds_forgives_the_earlier_failures():
    lockout = Lockout()
    for second in range(9):
        lockout.failed(ADDRESS, float(second))

    lockout.forgiven(ADDRESS)
    for second in range(9):
        lockout.failed(ADDRESS, 20.0 + second)

    assert not lockout.shut_out(ADDRESS, 29.0)


def test_retry_after_names_the_seconds_left():
    lockout = Lockout()
    for second in range(10):
        lockout.failed(ADDRESS, float(second))

    assert lockout.retry_after(ADDRESS, 9.5) == 60
    assert lockout.retry_after(ADDRESS, 69.0) == 0
    assert lockout.retry_after("192.168.50.22", 9.5) == 0


def test_a_stored_value_is_a_hash_only_in_the_form_the_command_prints():
    assert is_a_hash(A_HASH)
    assert is_a_hash(f" {A_HASH}\n")

    assert not is_a_hash("")
    assert not is_a_hash("let me in")
    assert not is_a_hash("scrypt5536234"), "what sh leaves of the line without its quotes"
