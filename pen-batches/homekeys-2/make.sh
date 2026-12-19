#!/bin/bash
# Fill pen-batches/homekeys-2/ from pen-unified/: the hold begins the function.
#
# The owner, 2026-12-19: the hold goes into the function already recording,
# not merely into the page. CastleHome.qml learns openAndBegin (the page the
# card opens is told to begin once it is on top), and the two pages the holds
# open learn beginByKey: MemoPage starts the memo at once — letting the key
# go is its own stop — and RecorderPage starts the recorder at once. It rides
# on homekeys-1 already applied: the same three files, one slice further.
# The manifest is written here and not edited by hand.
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
    echo "# The hold begins the function: 语音速记 opens already listening, the"
    echo "# key's release saves the memo; 录音 opens already recording, a tap of"
    echo "# either key ends it. Rides on homekeys-1 (applied 2026-12-19 16:15)."
    for f in CastleHome.qml MemoPage.qml RecorderPage.qml; do
        line "$f" "$U/$f" 644
        cp "$SRC/$f" "$HERE/$f"
    done
} >"$HERE/manifest"
chmod 644 "$HERE"/*.qml
echo "homekeys-2 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, CastleHome.qml $(shasum -a 256 "$HERE/CastleHome.qml" | cut -c1-12), MemoPage.qml $(shasum -a 256 "$HERE/MemoPage.qml" | cut -c1-12), RecorderPage.qml $(shasum -a 256 "$HERE/RecorderPage.qml" | cut -c1-12)"
