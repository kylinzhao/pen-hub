#!/bin/bash
# Fill pen-batches/volume-1/ from pen-unified/: the volume page and the home
# that opens it (2026-12-19: the owner asked for a dedicated volume adjuster
# inside 设置, “便于我不知道怎么调节的时候进去调”). Two files, both ours:
# VolumePage.qml, new, and CastleHome.qml, whose 设置 card opens the page
# instead of the stock settings — the stock settings stay one tap deeper,
# under the page's 更多设置. Nothing shared changes: no helper, no dispatcher,
# no art, no built binary.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
SRC="$ROOT/pen-unified"
U=/userdata/vibewand/unified

# Out with what the last fill put here: the old manifest names exactly that.
if [ -f "$HERE/manifest" ]; then
  while IFS='|' read -r local rest; do
    case "$local" in \#*|"") continue ;; esac
    rm -f "$HERE/$(echo "$local" | tr -d ' ')"
  done <"$HERE/manifest"
fi

line() { echo "$1 | $2 | $3"; }
{
  echo "# The volume page and the home that opens it: a dedicated volume adjuster"
  echo "# inside 设置, the stock settings one tap deeper under 更多设置. Both files"
  echo "# are ours; nothing shared changes."
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh from pen-unified/: do not edit by hand."
  for f in VolumePage.qml CastleHome.qml; do
    [ -s "$SRC/$f" ] || { echo "missing $SRC/$f" >&2; exit 1; }
    line "$f" "$U/$f" 644
    cp "$SRC/$f" "$HERE/$f"
  done
} >"$HERE/manifest"
echo "volume-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, the volume page and the home"
