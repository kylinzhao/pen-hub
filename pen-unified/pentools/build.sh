#!/bin/bash
# Build pentools for the TR205 pen (aarch64 Linux) on macOS using Apple clang +
# rust-lld, the way pen-unified/build.sh builds libqthook.so: no target headers,
# no libc, no libm, no start files. The program brings its own arithmetic, its
# own four memory helpers and its own entry point.
#
# The same sources build on this Mac for the tests: tests/test_pentools.py runs
#   cc -DPT_HOST -O2 -Wall -Wextra pt_*.c -o pentools-host
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LLD="${RUST_LLD:-$(find "$HOME/.rustup" -name "rust-lld" 2>/dev/null | head -1)}"
[ -x "$LLD" ] || { echo "rust-lld not found under ~/.rustup" >&2; exit 1; }
tmp="$(mktemp -d -t pentools-build)"
trap 'rm -rf "$tmp"' EXIT
FLAGS=(--target=aarch64-linux-gnu -nostdinc -DPT_PEN -ffreestanding -fno-builtin -fno-stack-protector
       -fno-ident -fno-math-errno -fno-asynchronous-unwind-tables -Oz -Wall -Wextra)
for src in "$HERE"/pt_*.c; do
  clang "${FLAGS[@]}" -c "$src" -o "$tmp/$(basename "${src%.c}").o"
done
# -Oz and stripped: the file must stay under the 49 KB that USB carries at once;
"$LLD" -flavor gnu -static --strip-all -e _start -o "$tmp/pentools" "$tmp"/pt_*.o
mv -f "$tmp/pentools" "$HERE/pentools"
chmod 755 "$HERE/pentools"
file "$HERE/pentools"
ls -l "$HERE/pentools" | awk '{print $5 " bytes"}'
