#!/bin/bash
# Fill pen-batches/unified-1/ from pen-unified/, pen_hub/share and pen-scripts/dicpen.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
for f in libqthook.so arkasr.so pen_cmd.sh stop_speech.sh capture_once.sh ask_once.sh voice_once.sh speak_once.sh readaloud_once.sh recorder_once.sh sharehttpd CastleRoot.qml CastleHome.qml VolumeKeys.qml VolumeKeys.js CapturePage.qml ChatPage.qml MemoPage.qml ReadaloudPage.qml RecorderPage.qml; do
  [ -f "$ROOT/pen-unified/$f" ] || { echo "missing pen-unified/$f (run pen-unified/build.sh, build_arkasr.sh or share_build.sh first)" >&2; exit 1; }
  cp "$ROOT/pen-unified/$f" "$HERE/$f"
done
# The page both servers serve: the pen's copy is this batch's share-index.html.
cp "$ROOT/src/pen_hub/share/index.html" "$HERE/share-index.html"
cp "$ROOT/pen-scripts/dicpen" "$HERE/dicpen"
chmod 755 "$HERE"/*.sh "$HERE"/*.so "$HERE/sharehttpd" "$HERE/dicpen"
chmod 644 "$HERE"/*.qml "$HERE/share-index.html"
echo "unified-1 filled: $(ls -lh "$HERE" | awk '/libqthook|arkasr|sharehttpd|capture_once|ask_once|Castle|Capture|Chat|Memo|Readaloud|Recorder|share-index|dicpen/{print $9 " (" $5 ")"}' | tr '\n' ' ')"
