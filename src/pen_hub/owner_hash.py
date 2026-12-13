"""Print the hash of a passphrase: python -m pen_hub.owner_hash.

The passphrase is typed twice and is not echoed. It is never an argument, so
it stays out of a shell history and of a process list. The printed line goes
into the environment as PEN_HUB_OWNER_PASSWORD_HASH. Exit status 2 when an
argument was passed, 1 when nothing was printed.
"""

from __future__ import annotations

import getpass
import sys

from pen_hub.owner import hash_passphrase

USAGE = "usage: python -m pen_hub.owner_hash   the passphrase is typed, never passed"


def main(argv: list[str]) -> int:
    if argv:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        first = getpass.getpass("Passphrase: ")
        again = getpass.getpass("Again: ")
    except (EOFError, KeyboardInterrupt):
        print(file=sys.stderr)
        return 1
    if not first.strip():
        print("The passphrase cannot be empty.", file=sys.stderr)
        return 1
    if first != again:
        print("The two entries differ. Nothing was printed.", file=sys.stderr)
        return 1
    print(hash_passphrase(first))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
