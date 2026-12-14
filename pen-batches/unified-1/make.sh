#!/bin/bash
# Fill pen-batches/unified-1/ from pen-unified/ and pen-scripts/dicpen.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
for f in libqthook.so capture_once.sh ask_once.sh CastleRoot.qml CastleHome.qml CapturePage.qml; do
  [ -f "$ROOT/pen-unified/$f" ] || { echo "missing pen-unified/$f (run pen-unified/build.sh first)" >&2; exit 1; }
  cp "$ROOT/pen-unified/$f" "$HERE/$f"
done
cp "$ROOT/pen-scripts/dicpen" "$HERE/dicpen"
chmod 755 "$HERE/libqthook.so" "$HERE/capture_once.sh" "$HERE/ask_once.sh" "$HERE/dicpen"
chmod 644 "$HERE/CastleRoot.qml" "$HERE/CastleHome.qml" "$HERE/CapturePage.qml"
echo "unified-1 filled: $(ls -lh "$HERE" | awk '/libqthook|capture_once|ask_once|Castle|Capture|dicpen/{print $9 " (" $5 ")"}' | tr '\n' ' ')"
