#!/bin/bash
# Fill pen-batches/games-1/ from pen-unified/ and pen-ui/assets/home/: the seven
# games on the pen (docs/research/plays/games.md, §14).
#
# The engine pengame, the helpers (games_once.sh, sums_once.sh, recite_once.sh),
# the pages and what they share (KeyMenu.qml, GameKit.js, VoiceKit.js), and the
# games' data (the scores and their index, the poems, the idioms and their
# pinyin) are this feature's own, and so are its cards: CastleHome.qml with the
# two pages the games added (§10) and the twenty-three pictures that differ
# from the trunk before it. pen_cmd.sh and dict_once.sh are shared with other
# sessions: the dispatcher goes on the pen as the trunk has it plus this
# feature's lines (game-*, sums-*, cards-* and recite-*), and dict_once.sh as
# the trunk has it plus the read-only cards-book of 单词自测卡; before the write
# the pen's copies are read and compared with the trunk's, so that another
# session's change on the pen is merged into the file that goes on, never
# replaced. The manifest is written here and not edited by hand.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
SRC="$ROOT/pen-unified"
U=/userdata/vibewand/unified
ART="$ROOT/pen-ui/assets/home"
[ -d "$ART" ] || { echo "missing pen-ui/assets/home (run scripts/build_home_art.py)" >&2; exit 1; }
[ -x "$SRC/pengame/pengame" ] || { echo "missing pen-unified/pengame/pengame (run pen-unified/pengame/build.sh)" >&2; exit 1; }
[ -s "$SRC/games/index.json" ] || { echo "missing pen-unified/games (run scripts/bake_scores.py)" >&2; exit 1; }

# Out with what the last fill put here: the old manifest names exactly that.
if [ -f "$HERE/manifest" ]; then
  while IFS='|' read -r local rest; do
    case "$local" in \#*|"") continue ;; esac
    rm -f "$HERE/$(echo "$local" | tr -d ' ')"
  done <"$HERE/manifest"
fi
rm -rf "$HERE/home" "$HERE/games"

line() { echo "$1 | $2 | $3"; }
{
  echo "# The seven games on the pen: the engine pengame, the helpers (and dict_once.sh with its"
  echo "# read-only cards-book), the pages and what they share, the games' data, the dispatcher's"
  echo "# lines, and the home with its two pages and the twenty-three pictures that differ."
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh from pen-unified/ and pen-ui/assets/home/: do not edit by hand."
  for f in pengame games_once.sh sums_once.sh recite_once.sh dict_once.sh \
           KeyMenu.qml GameKit.js VoiceKit.js \
           CopycatPage.qml LanesPage.qml DancingLinePage.qml MentalSumsPage.qml \
           WordCardsPage.qml PoemChainPage.qml IdiomChainPage.qml \
           pen_cmd.sh; do
    if [ "$f" = pengame ]; then from="$SRC/pengame/pengame"; else from="$SRC/$f"; fi
    [ -s "$from" ] || { echo "missing $from" >&2; exit 1; }
    mode=644
    case "$f" in *.sh|pengame) mode=755 ;; esac
    line "$f" "$U/$f" "$mode"
    cp "$from" "$HERE/$f"
  done
  mkdir -p "$HERE/games/scores"
  for f in index.json poems.json idioms.json pinyin.json; do
    [ -s "$SRC/games/$f" ] || { echo "missing pen-unified/games/$f" >&2; exit 1; }
    line "games/$f" "$U/games/$f" 644
    cp "$SRC/games/$f" "$HERE/games/$f"
  done
  for f in "$SRC"/games/scores/*.json; do
    n="$(basename "$f")"
    line "games/scores/$n" "$U/games/scores/$n" 644
    cp "$f" "$HERE/games/scores/$n"
  done
  line CastleHome.qml "$U/CastleHome.qml" 644
  cp "$SRC/CastleHome.qml" "$HERE/CastleHome.qml"
  mkdir -p "$HERE/home"
  for k in copycat lanes line sums cards poem idiom; do
    for f in glow-$k label-$k sig-$k; do
      line "home/$f.png" "/userdata/vibewand/assets/home/$f.png" 644
      cp "$ART/$f.png" "$HERE/home/$f.png"
    done
  done
  for f in title-4 title-5; do
    line "home/$f.png" "/userdata/vibewand/assets/home/$f.png" 644
    cp "$ART/$f.png" "$HERE/home/$f.png"
  done
} >"$HERE/manifest"
chmod 755 "$HERE/pengame" "$HERE"/games_once.sh "$HERE"/sums_once.sh "$HERE"/recite_once.sh "$HERE"/dict_once.sh "$HERE"/pen_cmd.sh
chmod 644 "$HERE"/*.qml "$HERE"/*.js "$HERE"/home/*.png "$HERE"/games/*.json "$HERE"/games/scores/*.json
echo "games-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, pengame $(shasum -a 256 "$HERE/pengame" | cut -c1-12) $(wc -c <"$HERE/pengame" | tr -d ' ') bytes, $(ls "$HERE/games/scores" | wc -l | tr -d ' ') scores, CastleHome.qml $(shasum -a 256 "$HERE/CastleHome.qml" | cut -c1-12)"
