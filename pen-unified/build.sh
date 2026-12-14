#!/bin/bash
# Build libqthook.so for the TR205 pen (aarch64 Linux) on macOS using Apple clang + rust-lld.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LLD="${RUST_LLD:-$(find "$HOME/.rustup" -name "rust-lld" 2>/dev/null | head -1)}"
[ -x "$LLD" ] || { echo "rust-lld not found under ~/.rustup" >&2; exit 1; }
tmp="$(mktemp -d -t pen-unified-build)"
trap 'rm -rf "$tmp"' EXIT
clang --target=aarch64-linux-gnu -nostdinc -fPIC -O2 -fno-builtin -Wall -Wextra \
  -c "$HERE/qt_load_hook.c" -o "$tmp/qt_load_hook.o"
"$LLD" -flavor gnu -shared -o "$tmp/libqthook.so" "$tmp/qt_load_hook.o"
mv -f "$tmp/libqthook.so" "$HERE/libqthook.so"
chmod 755 "$HERE/libqthook.so"
file "$HERE/libqthook.so"
ls -lh "$HERE/libqthook.so"
