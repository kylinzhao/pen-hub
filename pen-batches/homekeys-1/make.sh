#!/bin/bash
# Fill pen-batches/homekeys-1/ from pen-unified/: the side keys of the home.
#
# The home hears a held side key now (the owner, 2026-12-19: 音量加 held three
# seconds opens 语音速记, 音量减 held ten the 录音): HomeKeys.qml is new, and
# CastleHome.qml and HomeTile.qml carry its wiring and the gold line of the
# hold. The pages the holds open are not in this batch: they are on flash
# already (MemoPage.qml of memos-1, RecorderPage.qml of recorder-2), and
# check.sh refuses to run without them. The manifest is written here and not
# edited by hand.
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
    echo "# The side keys of the home: a held 音量加 of about three seconds opens"
    echo "# 语音速记, a held 音量减 of about ten the 录音, with the card lit and a"
    echo "# gold line for how much is left; a tap keeps the factory's volume."
    for f in HomeKeys.qml CastleHome.qml HomeTile.qml; do
        line "$f" "$U/$f" 644
        cp "$SRC/$f" "$HERE/$f"
    done
} >"$HERE/manifest"
chmod 644 "$HERE"/*.qml
echo "homekeys-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, HomeKeys.qml $(shasum -a 256 "$HERE/HomeKeys.qml" | cut -c1-12), CastleHome.qml $(shasum -a 256 "$HERE/CastleHome.qml" | cut -c1-12)"
