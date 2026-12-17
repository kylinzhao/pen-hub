#!/bin/bash
# Fill pen-batches/drop-readaloud-1/ from pen-unified/ and pen-ui/assets/home:
# the home without 朗读.
#
# The owner dropped 朗读 on 2026-12-17, the page of the texts pushed from the
# backend (“这个功能没什么用，删掉”). In the one system a push could not reach
# the pen at all: the hub speaks to a pen only through vibewandd, which the
# wrapper does not start there. The batch carries what the home changes, for a
# pen that carries other sessions' files (a whole unified-1 would put their
# pages back): CastleHome.qml (说与听 is three tall cards now) and the nine
# pictures of the three cards that became tall. post.sh takes the five files
# nothing opens any more into this batch's backups and off the pen;
# after-rollback.sh puts them back. The manifest is written here and not edited
# by hand.
#
# pen_cmd.sh is not in it, on purpose. The dispatcher is the file every branch
# adds a line to (the music library's lib-* verbs went to the pen at 11:37 on
# 2026-12-17, in music-2): this batch's copy would take their lines off. The
# dispatcher on the pen may name the readaloud verbs until the branches are
# merged; nothing calls them once the card is gone. check.sh refuses to write
# over a home that is not the trunk's of 2026-12-16.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
U=/userdata/vibewand/unified
ART="$ROOT/pen-ui/assets/home"
PICTURES="sig-chat glow-chat label-chat sig-memo glow-memo label-memo sig-record glow-record label-record"

# Out with what the last fill put here: the old manifest names exactly that.
if [ -f "$HERE/manifest" ]; then
  while IFS='|' read -r local rest; do
    case "$local" in \#*|"") continue ;; esac
    rm -f "$HERE/$(echo "$local" | tr -d ' ')"
  done <"$HERE/manifest"
fi
rm -rf "$HERE/home"
mkdir -p "$HERE/home"

line() { echo "$1 | $2 | $3"; }
{
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh from pen-unified/ and pen-ui/assets/home: do not edit by hand."
  echo "# The home without 朗读 (the owner, 2026-12-17: no use for it): 说与听 is"
  echo "# three tall cards. Narrow on purpose, for a pen that carries other sessions'"
  echo "# files; the dispatcher stays what the pen has."
  line CastleHome.qml "$U/CastleHome.qml" 644
  cp "$ROOT/pen-unified/CastleHome.qml" "$HERE/CastleHome.qml"
  for n in $PICTURES; do
    line "home/$n.png" "/userdata/vibewand/assets/home/$n.png" 644
    cp "$ART/$n.png" "$HERE/home/$n.png"
  done
} >"$HERE/manifest"
chmod 644 "$HERE/CastleHome.qml" "$HERE/home/"*.png
echo "drop-readaloud-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, CastleHome.qml $(shasum -a 256 "$HERE/CastleHome.qml" | cut -c1-12)"
