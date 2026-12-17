#!/bin/bash
# Fill pen-batches/storage-1/ from pen-unified/ and pen-scripts/: 录音's and
# 我的音乐's folders move to the pen's big partition (docs/research/recorder.md
# section 2).
#
# The four helpers are shared with other batches and differ from the pen's only
# in the folder they name by default; to_store.sh is this batch's own and comes
# from pen-scripts/. The pre-flight writes over no helper that is neither the
# one this batch was cut from nor this batch's own, and the hashes of the ones
# it was cut from are written into check.sh here from git, never by hand.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
SRC="$ROOT/pen-unified"
U=/userdata/vibewand/unified
# poteto/music-library when this was cut: the helpers as music-2 and unified-1
# put them on the pen (2026-12-17).
BASE="${BASE:-1c292dd}"
HELPERS="recorder_once.sh memo_once.sh lib_once.sh lib_play.sh"

# Out with what the last fill put here: the old manifest names exactly that.
if [ -f "$HERE/manifest" ]; then
  while IFS='|' read -r local rest; do
    case "$local" in \#*|"") continue ;; esac
    rm -f "$HERE/$(echo "$local" | tr -d ' ')"
  done <"$HERE/manifest"
fi

before="$HERE/.before"
: >"$before"
for f in $HELPERS; do
  echo "$(git -C "$ROOT" show "$BASE:pen-unified/$f" | shasum -a 256 | cut -c1-64)  $f" >>"$before"
done
# awk on a Mac takes no new line in a -v string, so the lines travel in a file.
awk 'NR == FNR { hold = hold $0 "\n"; next } $0 == "#@BEFORE@" { printf "%s", hold; next } { print }' \
  "$before" "$HERE/check.src" >"$HERE/check.sh"
rm -f "$before"

line() { echo "$1 | $2 | $3"; }
{
  echo "# 录音 and 我的音乐 on the pen's big partition: the four helpers that name"
  echo "# /mnt/sdcard/vibewand by default, and the one-time move."
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh from pen-unified/ and pen-scripts/: do not edit by hand."
  for f in $HELPERS; do
    line "$f" "$U/$f" 755
    cp "$SRC/$f" "$HERE/$f"
  done
  line to_store.sh "$U/to_store.sh" 755
  cp "$ROOT/pen-scripts/to_store.sh" "$HERE/to_store.sh"
} >"$HERE/manifest"
chmod 755 "$HERE"/*.sh
echo "storage-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, cut from $BASE; to_store.sh $(shasum -a 256 "$HERE/to_store.sh" | cut -c1-12)"
