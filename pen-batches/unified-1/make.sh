#!/bin/bash
# Fill pen-batches/unified-1/ from pen-unified/ and pen-scripts/dicpen.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
for f in libqthook.so arkasr.so pen_cmd.sh stop_speech.sh capture_once.sh ask_once.sh voice_once.sh speak_once.sh readaloud_once.sh CastleRoot.qml CastleHome.qml CapturePage.qml ChatPage.qml MemoPage.qml ReadaloudPage.qml; do
  [ -f "$ROOT/pen-unified/$f" ] || { echo "missing pen-unified/$f (run pen-unified/build.sh and build_arkasr.sh first)" >&2; exit 1; }
  cp "$ROOT/pen-unified/$f" "$HERE/$f"
done
cp "$ROOT/pen-scripts/dicpen" "$HERE/dicpen"
chmod 755 "$HERE"/*.sh "$HERE"/*.so "$HERE/dicpen"
chmod 644 "$HERE"/*.qml
echo "unified-1 filled: $(ls -lh "$HERE" | awk '/libqthook|arkasr|capture_once|ask_once|Castle|Capture|dicpen/{print $9 " (" $5 ")"}' | tr '\n' ' ')"
