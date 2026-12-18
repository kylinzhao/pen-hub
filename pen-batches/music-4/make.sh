#!/bin/bash
# Fill pen-batches/music-4/ out of pen-batches/unified-1/: the fix of 传歌
# (2026-12-18). Two files: the helper's share verbs pass the recorder its own
# verb, and the player page says why a share was refused.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ONE="$HERE/../unified-1"
bash "$ONE/make.sh" >/dev/null
{
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh out of unified-1: do not edit by hand."
  grep -E '^ *(LibraryPage[.]qml|lib_once[.]sh) \|' "$ONE/manifest"
} >"$HERE/manifest"
while IFS='|' read -r local rest; do
  case "$local" in \#*|"") continue ;; esac
  n="$(echo "$local" | tr -d ' ')"
  cp "$ONE/$n" "$HERE/$n"
done <"$HERE/manifest"
chmod 755 "$HERE/lib_once.sh"
chmod 644 "$HERE/LibraryPage.qml"
echo "music-4 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, 传歌's fix"
