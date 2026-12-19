#!/bin/bash
# Fill pen-batches/music-5/ out of pen-batches/unified-1/: a song with no tag
# is named after its file on the phone (2026-12-18, after one came out as
# cb0ym81i). Three files: the page sends the file's name with an upload, the
# server hands it to the hook after the part's name, the helper names the song.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ONE="$HERE/../unified-1"
bash "$ONE/make.sh" >/dev/null
{
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh out of unified-1: do not edit by hand."
  grep -E '^ *(lib_once[.]sh|sharehttpd|share-index[.]html) \|' "$ONE/manifest"
} >"$HERE/manifest"
while IFS='|' read -r local rest; do
  case "$local" in \#*|"") continue ;; esac
  n="$(echo "$local" | tr -d ' ')"
  cp "$ONE/$n" "$HERE/$n"
done <"$HERE/manifest"
chmod 755 "$HERE/lib_once.sh" "$HERE/sharehttpd"
chmod 644 "$HERE/share-index.html"
echo "music-5 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, a song with no tag keeps its file's name"
