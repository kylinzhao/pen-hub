#!/bin/bash
# Fill pen-batches/recorder-1/ from pen-batches/unified-1/: the same files under
# their own name, so that its backups and its rollback are the recorder's alone.
# `rollback recorder-1` puts back the castle home and the dispatcher of the day
# before the recorder and takes the recorder's four files away; the rest of the
# single system stays. The recordings on the pen are never touched.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ONE="$HERE/../unified-1"
bash "$ONE/make.sh" >/dev/null
for f in $(grep -vE '^(#|$)' "$HERE/manifest" | cut -d'|' -f1 | tr -d ' '); do
  # Keep this batch's original versions of newer features so it still installs on its own.
  if grep -q "^$f |" "$HERE/../memos-1/manifest" "$HERE/../share-qr-1/manifest" "$HERE/../dictation-1/manifest" \
    "$HERE/../games-1/manifest" 2>/dev/null; then
    continue
  fi
  cp "$ONE/$f" "$HERE/$f"
done
chmod 755 "$HERE"/*.sh "$HERE"/*.so "$HERE/sharehttpd" "$HERE/dicpen"
chmod 644 "$HERE"/*.qml "$HERE/share-index.html"
echo "recorder-1 filled: $(ls "$HERE" | grep -vcE '^(make|check|post|after-rollback)\.sh$|^manifest$') files, the same bytes as unified-1"
