"""The owner's lock: the hash of the passphrase, the sessions a login opens,
and the bound on guessing.

The hub never holds the passphrase. It holds `settings.owner_password_hash`,
the form `scrypt$N$r$p$<hex salt>$<hex hash>` that `python -m
pen_hub.owner_hash` prints. scrypt is slow on purpose. A guess costs the
guesser the same time the hub spends on the right answer. While the setting
is empty nobody can sign in, and with nobody signed in the backend stays shut.

A login opens a session: a token the browser carries in the `pen_hub_owner`
cookie and the hub keeps here, so a session ends with the hub or after twelve
hours without a look. Ten failed logins within a minute from one address shut
that address out for a minute.

Both clocks are the caller's `now`, the hub's `time.monotonic()`, so every
rule here can be checked without waiting for it to pass.
"""

from __future__ import annotations

import hashlib
import hmac
import math
import re
import secrets

# 2**16 rounds over 8 blocks on one lane takes about a tenth of a second on a
# development Mac and needs 64 MiB: nothing once in twelve hours, and a bound on
# how fast anyone can guess.
SCRYPT_N = 1 << 16
SCRYPT_R = 8
SCRYPT_P = 1
SALT_BYTES = 16
KEY_BYTES = 32

_FORM = re.compile(r"scrypt\$([0-9]+)\$([0-9]+)\$([0-9]+)\$((?:[0-9a-f]{2})+)\$((?:[0-9a-f]{2})+)")

COOKIE = "pen_hub_owner"
TOKEN_BYTES = 32
IDLE_S = 12 * 60 * 60
MINUTE_S = 60.0
FAILURES_THAT_SHUT_OUT = 10


def hash_passphrase(secret: str, *, n: int = SCRYPT_N) -> str:
    """The stored form of `secret`, made with a salt no other hash shares."""
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _scrypt(secret.strip(), salt, n, SCRYPT_R, SCRYPT_P, KEY_BYTES)
    return f"scrypt${n}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def is_a_hash(stored: str) -> bool:
    """Whether `stored` has the form `python -m pen_hub.owner_hash` prints."""
    return _FORM.fullmatch(stored.strip()) is not None


def verifies(stored: str, secret: str) -> bool:
    """Whether `secret` is the passphrase `stored` holds the hash of. A stored value
    that is not a hash of this form verifies nothing, so a wrong setting keeps the
    backend shut instead of opening it. Spaces around a passphrase are not part of it."""
    match = _FORM.fullmatch(stored.strip())
    if match is None:
        return False
    cost, block, lane, salt, expected = match.groups()
    wanted = bytes.fromhex(expected)
    try:
        shown = _scrypt(
            secret.strip(), bytes.fromhex(salt), int(cost), int(block), int(lane), len(wanted)
        )
    except (ValueError, MemoryError, OverflowError):
        # A cost this machine cannot pay is a setting nobody can satisfy.
        return False
    return hmac.compare_digest(shown, wanted)


def _scrypt(secret: str, salt: bytes, n: int, r: int, p: int, length: int) -> bytes:
    # Room for the blocks scrypt fills and for the lanes it mixes them through.
    memory = 128 * n * r * (p + 1)
    return hashlib.scrypt(
        secret.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=memory, dklen=length
    )


class Sessions:
    """The logins this run has opened: each cookie's token and when it was last seen."""

    def __init__(self) -> None:
        self._last_seen: dict[str, float] = {}

    def open(self, now: float) -> str:
        """A session just opened. Answers the token its cookie carries: random bytes,
        and what stands between the LAN and the child's records."""
        for token, seen in list(self._last_seen.items()):
            if now - seen >= IDLE_S:
                del self._last_seen[token]
        token = secrets.token_urlsafe(TOKEN_BYTES)
        self._last_seen[token] = now
        return token

    def holds(self, token: str, now: float) -> bool:
        """Whether `token` names a session not yet twelve hours idle. A look is a visit."""
        seen = self._last_seen.get(token)
        if seen is None or now - seen >= IDLE_S:
            return False
        self._last_seen[token] = now
        return True

    def close(self, token: str) -> None:
        self._last_seen.pop(token, None)


class Lockout:
    """The failed logins from each address. Ten within a minute shut that address
    out for a minute."""

    def __init__(self) -> None:
        self._failures: dict[str, list[float]] = {}
        self._shut_until: dict[str, float] = {}

    def shut_out(self, address: str, now: float) -> bool:
        """Whether `address` is inside the minute its tenth failure started."""
        return self._shut_until.get(address, 0.0) > now

    def retry_after(self, address: str, now: float) -> int:
        """The seconds until `address` may try again, rounded up."""
        return max(0, math.ceil(self._shut_until.get(address, 0.0) - now))

    def failed(self, address: str, now: float) -> None:
        """A login from `address` failed at `now`."""
        fresh = [moment for moment in self._failures.get(address, ()) if now - moment < MINUTE_S]
        if len(fresh) == FAILURES_THAT_SHUT_OUT - 1:
            # The minute starts at this failure, and nothing is carried past its end.
            del self._failures[address]
            self._shut_until[address] = now + MINUTE_S
        else:
            self._failures[address] = [*fresh, now]

    def forgiven(self, address: str) -> None:
        """`address` signed in, so its earlier failures count for nothing."""
        self._failures.pop(address, None)
