"""Run the hub on this machine: python -m pen_hub.

The settings come from the environment (PEN_HUB_<FIELD>). One line names the
ports once the hub is listening. SIGINT (Ctrl-C) and SIGTERM stop it cleanly:
no traceback, exit 0.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys

from pen_hub.app import Hub
from pen_hub.config import settings_from_env


async def _serve() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    hub = await Hub.start(settings_from_env())
    await stop.wait()
    await hub.stop()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        asyncio.run(_serve())
    except FileNotFoundError as error:
        print(f"pen-hub: {error}", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
