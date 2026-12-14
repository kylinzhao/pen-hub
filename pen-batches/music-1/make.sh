#!/bin/bash
# Fill pen-batches/music-1/ from pen-batches/unified-1/: the same files, the
# same manifest and the same pre-flight under their own name, so that its
# backups and its rollback are the music room's alone. `unified-1` was first
# applied on 2026-12-14 and keeps that day's backups: applied again under that
# name it could only roll the whole castle back. `rollback music-1` puts back
# the castle of the day before the music room, the recorder in it, and takes
# the music room's files away. Recordings and the rest of the single system stay.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ONE="$HERE/../unified-1"
bash "$ONE/make.sh" >/dev/null
# Out with what the last fill put here: the old manifest names exactly that.
if [ -f "$HERE/manifest" ]; then
  while IFS='|' read -r local rest; do
    case "$local" in \#*|"") continue ;; esac
    rm -f "$HERE/$(echo "$local" | tr -d ' ')"
  done <"$HERE/manifest"
fi
rmdir "$HERE/data" 2>/dev/null || true
mkdir -p "$HERE/data"
for f in $(grep -vE '^(#|$)' "$ONE/manifest" | cut -d'|' -f1 | tr -d ' '); do
  cp "$ONE/$f" "$HERE/$f"
done
cp "$ONE/manifest" "$HERE/manifest"
cp "$ONE/check.sh" "$HERE/check.sh"
chmod 755 "$HERE"/*.sh "$HERE/libqthook.so" "$HERE/pentools" "$HERE/sharehttpd" "$HERE/dicpen"
find "$HERE" -type f \( -name '*.qml' -o -name '*.js' -o -name '*.json' -o -name '*.cfg' -o -name '*.html' \) -exec chmod 644 {} +
echo "music-1 filled: $(grep -cvE '^(#|$)' "$HERE/manifest") manifest lines, the same bytes as unified-1"
