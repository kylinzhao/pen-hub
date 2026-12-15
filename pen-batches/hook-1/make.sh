#!/bin/bash
# Fill pen-batches/hook-1/ from its sources: The hook alone: its sockets close on exec, so no helper keeps the port when the app is restarted.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cp "$HERE/../../pen-unified/libqthook.so" "$HERE/libqthook.so" && chmod 755 "$HERE/libqthook.so"
echo "hook-1 filled: "
