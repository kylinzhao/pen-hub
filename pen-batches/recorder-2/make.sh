#!/bin/bash
# Fill pen-batches/recorder-2/ from pen-batches/recorder-1/: the five files that
# are the recorder's own, under a name of its own.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ONE="$HERE/../recorder-1"
bash "$ONE/make.sh" >/dev/null
for f in $(grep -vE '^(#|$)' "$HERE/manifest" | cut -d'|' -f1 | tr -d ' '); do
  cp "$ONE/$f" "$HERE/$f"
done
chmod 755 "$HERE"/*.sh "$HERE/sharehttpd"
chmod 644 "$HERE"/*.qml
echo "recorder-2 filled: $(grep -vcE '^(#|$)' "$HERE/manifest") files, the recorder's own"
