#!/bin/bash
# Build arkasr.so for the TR205 pen (aarch64 Linux, glibc 2.29) on macOS with
# Apple clang and rust-lld, with no target headers and no target libraries.
#
# The result is a shared object whose constructor does the work; the pen runs
# it as LD_PRELOAD on /bin/true. It names libc.so.6 and libdl.so.2 as
# dependencies so the loader brings them in; for the link those two are empty
# stubs built here, because the pen's real ones are not on this Mac.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LLD="${RUST_LLD:-$(find "$HOME/.rustup" -name "rust-lld" 2>/dev/null | head -1)}"
[ -x "$LLD" ] || { echo "rust-lld not found under ~/.rustup" >&2; exit 1; }
work="$(mktemp -d -t pen-arkasr)"
trap 'rm -rf "$work"' EXIT

printf 'int pen_hub_stub(void) { return 0; }\n' >"$work/stub.c"
clang --target=aarch64-linux-gnu -nostdinc -fPIC -c "$work/stub.c" -o "$work/stub.o"
for lib in libc.so.6 libdl.so.2; do
  "$LLD" -flavor gnu -shared -soname "$lib" -o "$work/$lib" "$work/stub.o"
done
clang --target=aarch64-linux-gnu -nostdinc -fPIC -O2 -fno-builtin -Wall -Wextra \
  -c "$HERE/arkasr.c" -o "$work/arkasr.o"
"$LLD" -flavor gnu -shared -o "$work/arkasr.so" "$work/arkasr.o" \
  -L "$work" -l:libc.so.6 -l:libdl.so.2
mv -f "$work/arkasr.so" "$HERE/arkasr.so"
chmod 755 "$HERE/arkasr.so"
file "$HERE/arkasr.so"
ls -l "$HERE/arkasr.so" | awk '{print $5, $9}'
