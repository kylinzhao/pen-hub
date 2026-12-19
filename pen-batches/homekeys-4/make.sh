#!/bin/bash
# Fill pen-batches/homekeys-4/ from pen-unified/: the recorder's hold is five
# seconds.
#
# The owner, 2026-12-19 evening: 录音功能，改成长按 5 秒 — the first ten were
# too long to wait out. HomeKeys.qml's goal for 音量减 moves 95→50 hundredths
# (about five seconds in the hand, counted from the factory's own long-press
# moment, as before). One file. It rides on homekeys-3 (applied 19:04). The
# manifest is written here and not edited by hand.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
SRC="$ROOT/pen-unified"
U=/userdata/vibewand/unified

# Out with what the last fill put here: the old manifest names exactly that.
if [ -f "$HERE/manifest" ]; then
    while IFS='|' read -r local rest; do
        case "$local" in \#*|"") continue ;; esac
        rm -f "$HERE/$(echo "$local" | tr -d ' ')"
    done <"$HERE/manifest"
fi

line() { echo "$1 | $2 | $3"; }
{
    echo "# file in this directory | path on the pen | mode"
    echo "# Written by make.sh from pen-unified/: do not edit by hand."
    echo "# The recorder's hold is five seconds (the owner, 2026-12-19 evening:"
    echo "# 音量减 95→50 hundredths). Rides on homekeys-3 (applied 19:04)."
    line HomeKeys.qml "$U/HomeKeys.qml" 644
    cp "$SRC/HomeKeys.qml" "$HERE/HomeKeys.qml"
} >"$HERE/manifest"
chmod 644 "$HERE"/*.qml
echo "homekeys-4 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, HomeKeys.qml $(shasum -a 256 "$HERE/HomeKeys.qml" | cut -c1-12)"
