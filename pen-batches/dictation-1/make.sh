#!/bin/bash
# Fill pen-batches/dictation-1/ from pen-unified/, pen-ui/assets/home/ and
# pen-scripts/: 听写 on the pen (docs/research/dictation.md, sections 3, 5, 8 and 9).
#
# The helper dict_once.sh, its two pages, their button and the hand-over file
# are this feature's own, and so is its card: CastleHome.qml with the home laid
# out again (section 8) and the fourteen pictures that differ from the trunk
# before it, the three of 听写, the nine of the three cards that became wide
# cards and the first page's name. pen_cmd.sh and housekeeping.sh are shared
# with other sessions: each goes on the pen as the trunk has it plus this
# feature's lines (the dispatcher's `dict-*` line, the once-a-minute sync), and
# before the write the pen's copy is read and compared with the trunk's, so that
# another session's change on the pen is merged into the file that goes on,
# never replaced. The manifest is written here and not edited by hand.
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
  echo "# 听写 on the pen: the helper, its two pages, their button, the hand-over file, the"
  echo "# dispatcher's and housekeeping's lines, and the home with its card and the fourteen"
  echo "# pictures that differ from the trunk before it."
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh from pen-unified/, pen-ui/assets/home/ and pen-scripts/: do not edit by hand."
  for f in dict_once.sh DictationPage.qml DictationRunPage.qml DictButton.qml Dictation.js pen_cmd.sh; do
    mode=644
    case "$f" in *.sh) mode=755 ;; esac
    line "$f" "$U/$f" "$mode"
    cp "$SRC/$f" "$HERE/$f"
  done
  line housekeeping.sh /userdata/vibewand/housekeeping.sh 755
  cp "$ROOT/pen-scripts/housekeeping.sh" "$HERE/housekeeping.sh"
  line CastleHome.qml "$U/CastleHome.qml" 644
  cp "$SRC/CastleHome.qml" "$HERE/CastleHome.qml"
  mkdir -p "$HERE/home"
  for f in glow-dictation label-dictation sig-dictation title-0 \
           glow-words label-words sig-words glow-history label-history sig-history \
           glow-settings label-settings sig-settings; do
    line "home/$f.png" "/userdata/vibewand/assets/home/$f.png" 644
    cp "$ART/$f.png" "$HERE/home/$f.png"
  done
} >"$HERE/manifest"
chmod 755 "$HERE/dict_once.sh" "$HERE/pen_cmd.sh" "$HERE/housekeeping.sh"
chmod 644 "$HERE"/*.qml "$HERE"/*.js "$HERE/home"/*.png
echo "dictation-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, dict_once.sh $(shasum -a 256 "$HERE/dict_once.sh" | cut -c1-12), CastleHome.qml $(shasum -a 256 "$HERE/CastleHome.qml" | cut -c1-12)"
