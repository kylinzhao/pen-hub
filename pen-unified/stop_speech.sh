#!/bin/sh
# stop_speech.sh — silence the pen now, and stop whatever was about to speak:
# the player, the pen's offline voice, the script that feeds them, and a
# sentence still on its way from the plan's voice.
killall -q aplay 2>/dev/null || true
for p in $(ps -ef | awk '($8 == "curl" && /api\/v3\/plan\/tts/) || $9 == "--tts-test" || $10 ~ /speak_once[.]sh$/ {print $2}'); do
    kill "$p" 2>/dev/null || true
done
