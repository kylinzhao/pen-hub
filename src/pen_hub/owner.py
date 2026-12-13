"""The hash of the owner's passphrase, which is all the hub ever holds of it.

`python -m pen_hub.owner_hash` asks for the passphrase twice and prints its
hash, for `PEN_HUB_OWNER_PASSWORD_HASH`. The form is `scrypt$N$r$p$<hex salt>$
<hex hash>`: it names its own cost, so a hash made on one machine verifies on
another. scrypt is slow on purpose. A guess costs the guesser the same time the
hub spends on the right answer.
"""

from __future__ import annotations

import hashlib
import hmac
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


def hash_passphrase(secret: str, *, n: int = SCRYPT_N) -> str:
    """The stored form of `secret`, made with a salt no other hash shares."""
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _scrypt(secret.strip(), salt, n, SCRYPT_R, SCRYPT_P, KEY_BYTES)
    return f"scrypt${n}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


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
