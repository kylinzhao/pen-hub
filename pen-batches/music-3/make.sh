#!/bin/bash
# Fill pen-batches/music-3/ out of pen-batches/unified-1/: the pages of 我的音乐
# and the home's card (docs/research/music.md, step 3). The two pages are this
# feature's own; CastleHome.qml and PenKit.js are shared and carry only this
# feature's additions; the pictures are the card's and the one sigil the redraw
# cleaned. No helper is in it: the pen's helpers are the storage batch's.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ONE="$HERE/../unified-1"
HOMEB="$HERE/../home-1"
bash "$ONE/make.sh" >/dev/null
bash "$HOMEB/make.sh" >/dev/null
{
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh out of unified-1 and home-1: do not edit by hand."
  grep -E '^ *(LibraryPage[.]qml|TrackListPage[.]qml|CastleHome[.]qml|PenKit[.]js) \|' "$ONE/manifest"
  grep -E '^ *home/(sig-library|glow-library|label-library|sig-history)[.]png \|' "$HOMEB/manifest"
} >"$HERE/manifest"
rm -rf "$HERE/home"
while IFS='|' read -r local rest; do
  case "$local" in \#*|"") continue ;; esac
  n="$(echo "$local" | tr -d ' ')"
  mkdir -p "$HERE/$(dirname "$n")"
  if [[ "$n" == home/* ]]; then cp "$HOMEB/$n" "$HERE/$n"; else cp "$ONE/$n" "$HERE/$n"; fi
done <"$HERE/manifest"
chmod 644 "$HERE"/*.qml "$HERE"/*.js "$HERE"/home/*.png
echo "music-3 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, the pages and the home's card"
