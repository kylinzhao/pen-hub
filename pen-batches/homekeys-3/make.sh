#!/bin/bash
# Fill pen-batches/homekeys-3/ from pen-unified/: the id the hold's handler
# uses.
#
# The pen logged at 17:22 (found by the wifi-icon session):
# `CastleHome.qml:443 ReferenceError: homeKeys is not defined` — the hold's
# onHoldStarted called `homeKeys.targetOf(key)`, but that id lived only
# inside HomeKeys.qml; the instance declared in CastleHome.qml had none, so
# the hold opened its page while the turn-and-light feedback threw. This
# batch gives the instance its id (`HomeKeys { id: homeKeys ... }`) and is
# one file: CastleHome.qml. It rides on homekeys-2 (applied 18:42). The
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
    echo "# The id the hold's handler uses: HomeKeys { id: homeKeys } in the"
    echo "# home, so onHoldStarted's homeKeys.targetOf(key) resolves. Rides on"
    echo "# homekeys-2 (applied 2026-12-19 18:42)."
    line CastleHome.qml "$U/CastleHome.qml" 644
    cp "$SRC/CastleHome.qml" "$HERE/CastleHome.qml"
} >"$HERE/manifest"
chmod 644 "$HERE"/*.qml
echo "homekeys-3 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, CastleHome.qml $(shasum -a 256 "$HERE/CastleHome.qml" | cut -c1-12)"
