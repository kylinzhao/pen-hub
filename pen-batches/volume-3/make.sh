#!/bin/bash
# Fill pen-batches/volume-3/ from pen-unified/: the settings card goes back to
# the stock page, and the volume page comes off the pen (the owner tried the
# page and chose “回到原厂那页”, 2026-12-19 evening).
#
# VolumeKeys.qml and CastleHome.qml go as the trunk has them — CastleHome
# carries homekeys-4 and wifi-icon-2, which reached the pen after volume-2, so
# volume-2's own rollback would have restored stale bytes. VolumePage.qml is
# not in the batch: post.sh removes it (and its qmlc) after the copy, the way
# the pen can take a file away. The manifest is written here, not by hand.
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
  echo "# The settings card back to the stock page: VolumeKeys.qml and CastleHome.qml"
  echo "# as the trunk has them; post.sh removes VolumePage.qml and its qmlc."
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh from pen-unified/: do not edit by hand."
  for f in VolumeKeys.qml CastleHome.qml; do
    [ -s "$SRC/$f" ] || { echo "missing $SRC/$f" >&2; exit 1; }
    line "$f" "$U/$f" 644
    cp "$SRC/$f" "$HERE/$f"
  done
} >"$HERE/manifest"

cat >"$HERE/post.sh" <<'POST'
#!/bin/sh
# The volume page leaves the pen: the home no longer names it.
rm -f /userdata/vibewand/unified/VolumePage.qml /userdata/vibewand/unified/VolumePage.qmlc
sync
POST
chmod 644 "$HERE/post.sh"
echo "volume-3 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") files, and post.sh removes the page"
