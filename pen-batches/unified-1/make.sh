#!/bin/bash
# Fill pen-batches/unified-1/ from pen-unified/ and pen-scripts/dicpen, and
# write its manifest. Everything pen-unified ships to the pen goes into the
# batch, so a new page, helper or data file is in the next
# `tools/pen_batch.sh check unified-1` by itself; the manifest is written here
# and not edited by hand.
#
# Shipped: libqthook.so, pentools (built), every *.sh of pen-unified except
# build.sh and push_cloud_env.sh, every *.qml, *.js, *.json and *.cfg, everything under data/, and
# the wrapper dicpen to its two places. The batch's own four scripts stay.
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
rm -rf "$HERE/data"
mkdir -p "$HERE/data"

[ -f "$SRC/libqthook.so" ] || { echo "missing pen-unified/libqthook.so (run pen-unified/build.sh)" >&2; exit 1; }
[ -f "$SRC/pentools/pentools" ] || { echo "missing pen-unified/pentools/pentools (run pen-unified/pentools/build.sh)" >&2; exit 1; }

line() { echo "$1 | $2 | $3"; }
{
  echo "# file in this directory | path on the pen | mode"
  echo "# Written by make.sh from pen-unified/: do not edit by hand."
  line libqthook.so "$U/libqthook.so" 755
  cp "$SRC/libqthook.so" "$HERE/libqthook.so"
  line pentools "$U/pentools" 755
  cp "$SRC/pentools/pentools" "$HERE/pentools"
  for f in "$SRC"/*.sh; do
    n="$(basename "$f")"
    # build.sh builds the hook here; push_cloud_env.sh is a Mac-side tool
    [ "$n" = build.sh ] || [ "$n" = push_cloud_env.sh ] && continue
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
  line dicpen /userdata/system/dicpen 755
  line dicpen /userdata/vibewand/dicpen 755
  cp "$ROOT/pen-scripts/dicpen" "$HERE/dicpen"
} >"$HERE/manifest"
chmod 755 "$HERE"/*.sh "$HERE/libqthook.so" "$HERE/pentools" "$HERE/dicpen"
chmod 644 "$HERE"/*.qml "$HERE"/*.js 2>/dev/null
chmod 644 "$HERE"/*.json "$HERE"/*.cfg 2>/dev/null || true
find "$HERE/data" -type f -exec chmod 644 {} +
echo "unified-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") manifest lines"
