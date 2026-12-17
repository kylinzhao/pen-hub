#!/bin/bash
# tools/pen_key_watch.sh SECONDS OUT.log — what a finger does to the pen's side keys.
#
# Builds tools/keyprobe/keyprobe if it is not built, pushes it to the pen's RAM,
# and watches the keys' ADC channel beside the input device for SECONDS (the probe
# counts milliseconds) while a
# person presses every key of the pen's body. The log comes back as OUT.log, for
# scripts/analyze_keywatch.py:
#
#   tools/pen_key_watch.sh 60 /tmp/keywatch.log
#   scripts/analyze_keywatch.py /tmp/keywatch.log
#
# Nothing under /userdata is touched. At any volume: 音量加 raises it as it does
# for a finger. Before every adb call it waits for no other adb client.
set -uo pipefail

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
HERE="$(cd "$(dirname "$0")" && pwd)"
SPAN="${1:?seconds to watch}"
OUT="${2:?where the log goes}"
BIN="$HERE/keyprobe/keyprobe"
REMOTE=/tmp/keyprobe

[ -x "$BIN" ] || bash "$HERE/keyprobe/build.sh" >/dev/null || { echo "keyprobe could not be built" >&2; exit 3; }
quiet() { while pgrep -f '[p]latform-tools/adb -s' >/dev/null; do sleep 2; done; }

quiet
"$ADB" -s "$SERIAL" push "$BIN" "$REMOTE" </dev/null >/dev/null || { echo "push failed" >&2; exit 3; }
"$ADB" -s "$SERIAL" shell "chmod 755 $REMOTE; rm -f /tmp/keywatch.log" </dev/null >/dev/null 2>&1
echo "press every key of the pen's body, each held for half a second: watching for ${SPAN} s from now" >&2
"$ADB" -s "$SERIAL" shell "$REMOTE W $((SPAN * 1000)) > /tmp/keywatch.log" </dev/null >/dev/null 2>&1
quiet
"$ADB" -s "$SERIAL" shell 'cat /tmp/keywatch.log' </dev/null | tr -d '\r' >"$OUT"
echo "saved $OUT ($(grep -c '^adc' "$OUT") channel lines, $(grep -c '^ev' "$OUT") key events): scripts/analyze_keywatch.py $OUT" >&2
