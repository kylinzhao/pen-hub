#!/bin/bash
# Build keyprobe for the TR205 pen (aarch64 Linux) on macOS, the way
# pen-unified/pentools/build.sh builds pentools: Apple clang and rust-lld, no
# target headers, no libc, no start files.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LLD="${RUST_LLD:-$(find "$HOME/.rustup" -name "rust-lld" 2>/dev/null | head -1)}"
[ -x "$LLD" ] || { echo "rust-lld not found under ~/.rustup" >&2; exit 1; }
tmp="$(mktemp -d -t keyprobe-build)"
trap 'rm -rf "$tmp"' EXIT
clang --target=aarch64-linux-gnu -nostdinc -ffreestanding -fno-builtin -fno-stack-protector \
  -fno-ident -fno-math-errno -fno-asynchronous-unwind-tables -Oz -Wall -Wextra -std=c11 \
  -c "$HERE/keyprobe.c" -o "$tmp/keyprobe.o"
"$LLD" -flavor gnu -static --strip-all -e _start -o "$tmp/keyprobe" "$tmp/keyprobe.o"
mv -f "$tmp/keyprobe" "$HERE/keyprobe"
chmod 755 "$HERE/keyprobe"
file "$HERE/keyprobe"
ls -l "$HERE/keyprobe" | awk '{print $5 " bytes"}'
