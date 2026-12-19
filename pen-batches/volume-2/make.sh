#!/bin/bash
# Fill pen-batches/volume-2/ from pen-unified/: the volume page and the home
# that opens it, and the keys they speak through (the owner, 2026-12-19: a
# dedicated adjuster inside 设置). VolumeKeys.qml rides along because VolumePage's
# adjusts needs it and the pen held the version before it: volume-1 missed it,
# and the push logged "Cannot assign to non-existent property adjusts").
# under the page's 更多设置. No helper, no dispatcher,
# no art, no built binary; the files go together, so one rollback undoes the feature.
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
  echo "# The volume page, the home that opens it, and the keys they speak through: a"
  echo "# inside 设置, the stock settings one tap deeper under 更多设置. VolumeKeys.qml is here because the page's adjusts needs it and the pen held the version before it: volume-1 missed it and the push logged "Cannot assign to non-existent property adjusts". All"
  echo "# are ours; nothing shared changes."
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh from pen-unified/: do not edit by hand."
  for f in VolumeKeys.qml VolumePage.qml CastleHome.qml; do
    [ -s "$SRC/$f" ] || { echo "missing $SRC/$f" >&2; exit 1; }
    line "$f" "$U/$f" 644
    cp "$SRC/$f" "$HERE/$f"
  done
} >"$HERE/manifest"
echo "volume-2 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, the volume page and the home"
