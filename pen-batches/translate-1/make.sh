#!/bin/bash
# Fill pen-batches/translate-1/ from its sources: 对话翻译 as our own page: heard and interpreted at home through the hub, away by the plan and GLM; the tile opens it.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cp "$HERE/../../pen-unified/TranslatePage.qml" "$HERE/TranslatePage.qml" && chmod 644 "$HERE/TranslatePage.qml"
cp "$HERE/../../pen-unified/CastleHome.qml" "$HERE/CastleHome.qml" && chmod 644 "$HERE/CastleHome.qml"
cp "$HERE/../../pen-unified/translate_once.sh" "$HERE/translate_once.sh" && chmod 755 "$HERE/translate_once.sh"
cp "$HERE/../../pen-unified/hear_once.sh" "$HERE/hear_once.sh" && chmod 755 "$HERE/hear_once.sh"
cp "$HERE/../../pen-unified/voice_once.sh" "$HERE/voice_once.sh" && chmod 755 "$HERE/voice_once.sh"
cp "$HERE/../../pen-unified/speak_once.sh" "$HERE/speak_once.sh" && chmod 755 "$HERE/speak_once.sh"
cp "$HERE/../../pen-unified/pen_cmd.sh" "$HERE/pen_cmd.sh" && chmod 755 "$HERE/pen_cmd.sh"
echo "translate-1 filled: "
