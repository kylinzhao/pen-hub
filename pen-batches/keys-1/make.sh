#!/bin/bash
# Fill pen-batches/keys-1/ from its sources: The pen's side keys on our pages, the six pages to the child's-screen rule, and the capture helper that waits for the exposure.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cp "$HERE/../../pen-unified/VolumeKeys.qml" "$HERE/VolumeKeys.qml" && chmod 644 "$HERE/VolumeKeys.qml"
cp "$HERE/../../pen-unified/VolumeKeys.js" "$HERE/VolumeKeys.js" && chmod 644 "$HERE/VolumeKeys.js"
cp "$HERE/../../pen-unified/ChatPage.qml" "$HERE/ChatPage.qml" && chmod 644 "$HERE/ChatPage.qml"
cp "$HERE/../../pen-unified/MemoPage.qml" "$HERE/MemoPage.qml" && chmod 644 "$HERE/MemoPage.qml"
cp "$HERE/../../pen-unified/ReadaloudPage.qml" "$HERE/ReadaloudPage.qml" && chmod 644 "$HERE/ReadaloudPage.qml"
cp "$HERE/../../pen-unified/RecorderPage.qml" "$HERE/RecorderPage.qml" && chmod 644 "$HERE/RecorderPage.qml"
cp "$HERE/../../pen-unified/CapturePage.qml" "$HERE/CapturePage.qml" && chmod 644 "$HERE/CapturePage.qml"
cp "$HERE/../../pen-unified/capture_once.sh" "$HERE/capture_once.sh" && chmod 755 "$HERE/capture_once.sh"
echo "keys-1 filled: "
