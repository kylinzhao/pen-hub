#!/bin/bash
# Fill pen-batches/voices-1/ from its sources: 音色, the voice the pen speaks
# with, chosen on a page that the factory 设置 grid opens.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cp "$HERE/../../pen-unified/CastleRoot.qml" "$HERE/CastleRoot.qml" && chmod 644 "$HERE/CastleRoot.qml"
cp "$HERE/../../pen-unified/SettingsVoiceRow.qml" "$HERE/SettingsVoiceRow.qml" && chmod 644 "$HERE/SettingsVoiceRow.qml"
cp "$HERE/../../pen-unified/VoicesPage.qml" "$HERE/VoicesPage.qml" && chmod 644 "$HERE/VoicesPage.qml"
cp "$HERE/../../pen-unified/voices.json" "$HERE/voices.json" && chmod 644 "$HERE/voices.json"
cp "$HERE/../../pen-unified/voices_once.sh" "$HERE/voices_once.sh" && chmod 755 "$HERE/voices_once.sh"
cp "$HERE/../../pen-unified/speak_once.sh" "$HERE/speak_once.sh" && chmod 755 "$HERE/speak_once.sh"
cp "$HERE/../../pen-unified/pen_cmd.sh" "$HERE/pen_cmd.sh" && chmod 755 "$HERE/pen_cmd.sh"
echo "voices-1 filled"
