#!/bin/bash
# Fill pen-batches/music-2/ out of pen-batches/unified-1/: 我的音乐, the seven
# files the feature puts on the pen. Three are its own (lib_once.sh, lib_play.sh,
# lib_stop.sh); four are shared and carry only this feature's additions
# (sharehttpd, share-index.html, recorder_once.sh, pen_cmd.sh). A pen that holds
# the trunk's unified-1 takes nothing else away.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ONE="$HERE/../unified-1"
bash "$ONE/make.sh" >/dev/null
{
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh out of unified-1: do not edit by hand."
  grep -E '^ *(lib_once[.]sh|lib_play[.]sh|lib_stop[.]sh|sharehttpd|share-index[.]html|recorder_once[.]sh|pen_cmd[.]sh) \|' "$ONE/manifest"
} >"$HERE/manifest"
while IFS='|' read -r local rest; do
  case "$local" in \#*|"") continue ;; esac
  cp "$ONE/$(echo "$local" | tr -d ' ')" "$HERE/$(echo "$local" | tr -d ' ')"
done <"$HERE/manifest"
chmod 755 "$HERE"/*.sh "$HERE/sharehttpd"
chmod 644 "$HERE/share-index.html"
echo "music-2 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, 我的音乐"
