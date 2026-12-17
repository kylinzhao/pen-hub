#!/bin/bash
# Fill pen-batches/unified-1/ from pen-unified/, pen_hub/share and pen-scripts/dicpen,
# and write its manifest. Everything pen-unified ships to the pen goes into the
# batch, so a new page, helper or data file is in the next
# `tools/pen_batch.sh check unified-1` by itself; the manifest is written here
# and not edited by hand.
#
# Shipped: every built library (libqthook.so, arkasr.so), pentools and sharehttpd,
# every *.sh of pen-unified except the Mac-side build scripts and push_cloud_env.sh,
# every *.qml, *.js, *.json and *.cfg, everything under data/, the share page
# from the package as share-index.html, and the wrapper dicpen to its two
# places. The batch's own four scripts stay.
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
rm -rf "$HERE/data" "$HERE/games"
mkdir -p "$HERE/data"

missing() { echo "missing $1 (run $2)" >&2; exit 1; }
[ -f "$SRC/libqthook.so" ] || missing pen-unified/libqthook.so pen-unified/build.sh
[ -f "$SRC/arkasr.so" ] || missing pen-unified/arkasr.so pen-unified/build_arkasr.sh
[ -f "$SRC/pentools/pentools" ] || missing pen-unified/pentools/pentools pen-unified/pentools/build.sh
[ -f "$SRC/sharehttpd" ] || missing pen-unified/sharehttpd pen-unified/share_build.sh
[ -f "$SRC/pengame/pengame" ] || missing pen-unified/pengame/pengame pen-unified/pengame/build.sh
[ -f "$ROOT/src/pen_hub/share/index.html" ] || missing src/pen_hub/share/index.html "git checkout of it"

line() { echo "$1 | $2 | $3"; }
{
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh from pen-unified/: do not edit by hand."
  # The built libraries: the hook and the plan's ear
  for f in "$SRC"/*.so; do
    [ -f "$f" ] || continue
    n="$(basename "$f")"
    line "$n" "$U/$n" 755
    cp "$f" "$HERE/$n"
  done
  line pentools "$U/pentools" 755
  cp "$SRC/pentools/pentools" "$HERE/pentools"
  line sharehttpd "$U/sharehttpd" 755
  cp "$SRC/sharehttpd" "$HERE/sharehttpd"
  line pengame "$U/pengame" 755
  cp "$SRC/pengame/pengame" "$HERE/pengame"
  # The page both servers serve: the pen's copy is this batch's share-index.html.
  line share-index.html "$U/share-index.html" 644
  cp "$ROOT/src/pen_hub/share/index.html" "$HERE/share-index.html"
  for f in "$SRC"/*.sh; do
    n="$(basename "$f")"
    # build.sh, share_build.sh and build_arkasr.sh build their binaries here; push_cloud_env.sh is a Mac-side tool
    case "$n" in build.sh | share_build.sh | build_arkasr.sh | push_cloud_env.sh) continue ;; esac
    line "$n" "$U/$n" 755
    cp "$f" "$HERE/$n"
  done
  for f in "$SRC"/*.qml "$SRC"/*.js "$SRC"/*.json "$SRC"/*.cfg; do
    [ -f "$f" ] || continue
    n="$(basename "$f")"
    line "$n" "$U/$n" 644
    cp "$f" "$HERE/$n"
  done
  if [ -d "$SRC/data" ]; then
    for f in "$SRC"/data/*; do
      [ -f "$f" ] || continue
      n="data/$(basename "$f")"
      line "$n" "$U/$n" 644
      cp "$f" "$HERE/$n"
    done
  fi
  # The games' data: their index, the poems and the idioms, and the scores.
  for d in games games/scores; do
    [ -d "$SRC/$d" ] || continue
    mkdir -p "$HERE/$d"
    for f in "$SRC"/$d/*.json; do
      [ -f "$f" ] || continue
      n="$d/$(basename "$f")"
      line "$n" "$U/$n" 644
      cp "$f" "$HERE/$n"
    done
  done
  line dicpen /userdata/system/dicpen 755
  line dicpen /userdata/vibewand/dicpen 755
  cp "$ROOT/pen-scripts/dicpen" "$HERE/dicpen"
} >"$HERE/manifest"
chmod 755 "$HERE"/*.sh "$HERE"/*.so "$HERE/pentools" "$HERE/pengame" "$HERE/sharehttpd" "$HERE/dicpen"
chmod 644 "$HERE"/*.qml "$HERE"/*.js "$HERE"/*.json "$HERE"/*.cfg "$HERE/share-index.html" 2>/dev/null || true
find "$HERE/data" "$HERE/games" -type f -exec chmod 644 {} + 2>/dev/null || true
echo "unified-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") manifest lines"
