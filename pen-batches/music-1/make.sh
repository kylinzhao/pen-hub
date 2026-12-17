#!/bin/bash
# Fill pen-batches/music-1/ with the music room alone, out of pen-batches/unified-1/.
# Three sessions write to one pen, so a batch carries what its own work added:
# every file of unified-1 that the single system's batch (recorder-1's list is
# the trunk's unified-1) does not have, which is the engine, the music room and
# its four plays; and the three files where the music room added its entry (the
# castle home, the dispatcher, the hook with GET /state). The recorder's and the
# speech's files are left as the pen has them. The pre-flight is unified-1's.
# `unified-1` keeps the backups of its first day (2026-12-14): applied again
# under that name it could only roll the whole castle back. `rollback music-1`
# puts the three back and takes the music room's files away.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ONE="$HERE/../unified-1"
SHARED="CastleHome.qml pen_cmd.sh libqthook.so"
bash "$ONE/make.sh" >/dev/null
# Out with what the last fill put here: the old manifest names exactly that.
if [ -f "$HERE/manifest" ]; then
  while IFS='|' read -r local rest; do
    case "$local" in \#*|"") continue ;; esac
    rm -f "$HERE/$(echo "$local" | tr -d ' ')"
  done <"$HERE/manifest"
fi
rmdir "$HERE/data" 2>/dev/null || true
mkdir -p "$HERE/data"
: >"$HERE/manifest.new"
while IFS='|' read -r local path mode; do
  case "$local" in \#*|"") continue ;; esac
  n="$(echo "$local" | tr -d ' ')"
  case "$n" in \
    memo_once.sh | ShareQr.js | ShareQrPanel.qml | \
      dict_once.sh | DictationPage.qml | DictationRunPage.qml | DictButton.qml | Dictation.js | \
      pengame | games/* | games_once.sh | sums_once.sh | recite_once.sh | KeyMenu.qml | GameKit.js | VoiceKit.js | \
      CopycatPage.qml | LanesPage.qml | DancingLinePage.qml | MentalSumsPage.qml | WordCardsPage.qml | \
      PoemChainPage.qml | IdiomChainPage.qml)
    continue ;;
  esac
  mine=0
  case " $SHARED " in *" $n "*) mine=1 ;; esac
  if [ "$mine" = 0 ] && grep -q "^$n |" "$HERE/../recorder-1/manifest"; then continue; fi
  cp "$ONE/$n" "$HERE/$n"
  printf '%s|%s|%s\n' "$local" "$path" "$mode" >>"$HERE/manifest.new"
done <"$ONE/manifest"
mv -f "$HERE/manifest.new" "$HERE/manifest"
cp "$ONE/check.sh" "$HERE/check.sh"
chmod 755 "$HERE"/*.sh "$HERE"/*.so "$HERE/pentools"
find "$HERE" -type f \( -name '*.qml' -o -name '*.js' -o -name '*.json' -o -name '*.cfg' -o -name '*.html' \) -exec chmod 644 {} +
echo "music-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") manifest lines, the music room alone out of unified-1"
