#!/bin/bash
# Fill pen-batches/home-1/ from pen-unified/, pen-ui/assets/home/ and the
# melody: the home alone.
#
# The home is CastleHome.qml with its two parts (HomeTile.qml and SpellLook.js), the pictures it draws with (scripts/build_home_art.py),
# under home/ as the page finds them at ../assets/home/, and the melody it
# plays when it first stands. The batch is for a pen that carries other
# sessions' files: a whole unified-1 from this branch would put their pages
# back. The manifest is written here and not edited by hand.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
SRC="$ROOT/pen-unified"
U=/userdata/vibewand/unified
ART="$ROOT/pen-ui/assets/home"
[ -d "$ART" ] || { echo "missing pen-ui/assets/home (run scripts/build_home_art.py)" >&2; exit 1; }

# Out with what the last fill put here: the old manifest names exactly that.
if [ -f "$HERE/manifest" ]; then
    while IFS='|' read -r local rest; do
        case "$local" in \#*|"") continue ;; esac
        rm -f "$HERE/$(echo "$local" | tr -d ' ')"
    done <"$HERE/manifest"
fi
rm -rf "$HERE/home"

line() { echo "$1 | $2 | $3"; }
{
    echo "# file in this directory | path on the pen | mode"
    echo "# Written by make.sh from pen-unified/ and pen-ui/assets/: do not edit by hand."
    echo "# The home alone, for a pen that carries other sessions' batches: a whole"
    echo "# unified-1 from this branch would put their pages back. The home has four"
    echo "# pages, three cards on the first and four on each of the others (the owner,"
    echo "# 2026-12-15 and 2026-12-17), and no card says more than its name: the"
    echo "# pictures of the home go with it, and the"
    echo "# melody it plays when it first stands (pen-ui/assets/boot-chime.mp3)."
    for f in CastleHome.qml HomeTile.qml SpellLook.js; do
        line "$f" "$U/$f" 644
        cp "$SRC/$f" "$HERE/$f"
    done
    line boot-chime.mp3 /userdata/vibewand/assets/boot-chime.mp3 644
    cp "$ROOT/pen-ui/assets/boot-chime.mp3" "$HERE/boot-chime.mp3"
    mkdir -p "$HERE/home"
    for f in "$ART"/*.png; do
        n="$(basename "$f")"
        line "home/$n" "/userdata/vibewand/assets/home/$n" 644
        cp "$f" "$HERE/home/$n"
    done
} >"$HERE/manifest"
chmod 644 "$HERE"/*.qml "$HERE"/*.js "$HERE"/*.mp3 "$HERE/home"/*.png
echo "home-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, CastleHome.qml $(shasum -a 256 "$HERE/CastleHome.qml" | cut -c1-12)"
