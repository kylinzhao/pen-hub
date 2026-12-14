#!/bin/bash
# Fills this batch from pen-ui/ (Main.qml and assets/*.png) and verifies every
# file named in manifest is present.
#
#   pen-batches/launcher-2/make.sh
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
SRC="$ROOT/pen-ui"

[ -f "$SRC/Main.qml" ] || { echo "missing $SRC/Main.qml" >&2; exit 1; }
[ -d "$SRC/assets" ] || { echo "missing $SRC/assets" >&2; exit 1; }

cp "$SRC/Main.qml" "$HERE/Main.qml"
rm -rf "$HERE/assets"
mkdir -p "$HERE/assets"
for f in "$SRC/assets"/*.png; do
  [ -f "$f" ] || continue
  cp "$f" "$HERE/assets/$(basename "$f")"
done

total=0
count=0
while IFS='|' read -r local _remote _mode; do
  rel="$(echo "$local" | tr -d ' ')"
  target="$HERE/$rel"
  [ -s "$target" ] || { echo "manifest file missing or empty after copy: $rel" >&2; exit 1; }
  sz="$(wc -c <"$target" | tr -d ' ')"
  total=$((total + sz))
  count=$((count + 1))
done < <(grep -vE '^(#|$)' "$HERE/manifest")

echo "batch launcher-2 filled: $count file(s), $total bytes total"
