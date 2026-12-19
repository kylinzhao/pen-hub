#!/bin/bash
# Fill pen-batches/hotspot-1/ from pen-unified/: the hotspot's own three files.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/../../pen-unified"
for f in $(grep -vE '^(#|$)' "$HERE/manifest" | cut -d'|' -f1 | tr -d ' '); do
  cp "$SRC/$f" "$HERE/$f"
done
chmod 755 "$HERE"/*.sh
chmod 644 "$HERE"/*.qml
echo "hotspot-1 filled: $(grep -vcE '^(#|$)' "$HERE/manifest") files, the hotspot's own"
