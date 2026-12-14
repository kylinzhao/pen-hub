#!/bin/bash
# Fill pen-batches/unified-1/ from pen-unified/ and pen-scripts/dicpen.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
for f in libqthook.so pen_cmd.sh capture_once.sh ask_once.sh voice_once.sh speak_once.sh readaloud_once.sh CastleRoot.qml CastleHome.qml CastleMusic.qml PenKit.js CapturePage.qml ChatPage.qml MemoPage.qml ReadaloudPage.qml; do
  [ -f "$ROOT/pen-unified/$f" ] || { echo "missing pen-unified/$f (run pen-unified/build.sh first)" >&2; exit 1; }
  cp "$ROOT/pen-unified/$f" "$HERE/$f"
done
cp "$ROOT/pen-scripts/dicpen" "$HERE/dicpen"
chmod 755 "$HERE"/*.sh "$HERE/libqthook.so" "$HERE/dicpen"
chmod 644 "$HERE"/*.qml "$HERE"/*.js
echo "unified-1 filled: $(ls -lh "$HERE" | awk '/libqthook|capture_once|ask_once|Castle|Capture|dicpen/{print $9 " (" $5 ")"}' | tr '\n' ' ')"
