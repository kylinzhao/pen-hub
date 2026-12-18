#!/bin/bash
# Fill pen-batches/music-6/ out of pen-batches/unified-1/: the free room the
# music tab of the share page shows is in bytes (2026-12-18, after the owner
# read “剩余 2.9 MB” on a pen with 2.86 GB free). One file: the helper, whose
# lib-list sent df's kilobytes where the design, the page and the recorder's
# list say bytes.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ONE="$HERE/../unified-1"
bash "$ONE/make.sh" >/dev/null
{
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh out of unified-1: do not edit by hand."
  grep -E '^ *(lib_once[.]sh) \|' "$ONE/manifest"
} >"$HERE/manifest"
while IFS='|' read -r local rest; do
  case "$local" in \#*|"") continue ;; esac
  cp "$ONE/$(echo "$local" | tr -d ' ')" "$HERE/$(echo "$local" | tr -d ' ')"
done <"$HERE/manifest"
chmod 755 "$HERE/lib_once.sh"
echo "music-6 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") file, the free room in bytes"
