#!/bin/bash
# Fill pen-batches/home-1/ from pen-unified/ and pen-ui/assets/spells/: the home alone.
#
# The home is CastleHome.qml with its three parts (SpellTile.qml, SpellCard.qml
# and SpellLook.js) and the pictures of the look it names, under spells/<look>/
# as the page finds them at ../assets/spells/<look>/. The batch is for a pen that
# carries other sessions' files: a whole unified-1 from this branch would put
# their pages back. The manifest is written here and not edited by hand.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
SRC="$ROOT/pen-unified"
U=/userdata/vibewand/unified

shipped_look() {
    sed -n 's/^    property string look: "\([a-z]*\)".*/\1/p' "$SRC/CastleHome.qml" | head -1
}
look="$(shipped_look)"
[ -n "$look" ] || { echo "CastleHome.qml names no look" >&2; exit 1; }
[ -d "$ROOT/pen-ui/assets/spells/$look" ] || {
    echo "missing pen-ui/assets/spells/$look (run scripts/build_spell_assets.py)" >&2
    exit 1
}

# Out with what the last fill put here: the old manifest names exactly that.
if [ -f "$HERE/manifest" ]; then
    while IFS='|' read -r local rest; do
        case "$local" in \#*|"") continue ;; esac
        rm -f "$HERE/$(echo "$local" | tr -d ' ')"
    done <"$HERE/manifest"
fi
rm -rf "$HERE/spells"

line() { echo "$1 | $2 | $3"; }
{
    echo "# file in this directory | path on the pen | mode"
    echo "# Written by make.sh from pen-unified/ and pen-ui/assets/spells/: do not edit by hand."
    echo "# The home alone, for a pen that carries other sessions' batches: a whole"
    echo "# unified-1 from this branch would put their pages back. On the home the"
    echo "# recorder is the first card of the second page, not a pill (the owner, 2026-12-15),"
    echo "# and every tile has its sigil: the pictures of the look $look go with it, and
# # the melody the home plays at boot (pen-ui/assets/boot-chime.mp3)."
    for f in CastleHome.qml SpellTile.qml SpellCard.qml SpellLook.js; do
        line "$f" "$U/$f" 644
        cp "$SRC/$f" "$HERE/$f"
    done
    # The melody the home plays when it first stands.
    line boot-chime.mp3 /userdata/vibewand/assets/boot-chime.mp3 644
    cp "$ROOT/pen-ui/assets/boot-chime.mp3" "$HERE/boot-chime.mp3"
    mkdir -p "$HERE/spells/$look"
    for f in "$ROOT/pen-ui/assets/spells/$look"/*.png; do
        n="$(basename "$f")"
        line "spells/$look/$n" "/userdata/vibewand/assets/spells/$look/$n" 644
        cp "$f" "$HERE/spells/$look/$n"
    done
} >"$HERE/manifest"
chmod 644 "$HERE"/*.qml "$HERE"/*.js "$HERE"/*.mp3 "$HERE/spells/$look"/*.png
echo "home-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, the look $look, CastleHome.qml $(shasum -a 256 "$HERE/CastleHome.qml" | cut -c1-12)"
