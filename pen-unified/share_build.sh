#!/bin/bash
# Build sharehttpd for the TR205 pen (aarch64 Linux) on macOS with Apple clang +
# rust-lld, the way pen-unified/build.sh builds libqthook.so: no target headers,
# no libc, no start files. The program brings its own system calls, its own
# four memory helpers and its own entry point.
#
# The same source builds on this Mac for the tests: tests/test_share_httpd.py runs
#   cc -DPT_HOST -O2 -Wall -Wextra pen-unified/share_httpd.c -o sharehttpd
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LLD="${RUST_LLD:-$(find "$HOME/.rustup" -name "rust-lld" 2>/dev/null | head -1)}"
[ -x "$LLD" ] || { echo "rust-lld not found under ~/.rustup" >&2; exit 1; }
tmp="$(mktemp -d -t sharehttpd-build)"
trap 'rm -rf "$tmp"' EXIT
clang --target=aarch64-linux-gnu -nostdinc -DPT_PEN -ffreestanding -fno-builtin \
  -fno-stack-protector -fno-ident -fno-math-errno -fno-asynchronous-unwind-tables \
  -fno-common -Os -Wall -Wextra -Werror -c "$HERE/share_httpd.c" -o "$tmp/share_httpd.o"
"$LLD" -flavor gnu -static -e _start -o "$tmp/sharehttpd" "$tmp/share_httpd.o"
mv -f "$tmp/sharehttpd" "$HERE/sharehttpd"
chmod 755 "$HERE/sharehttpd"
file "$HERE/sharehttpd"
ls -l "$HERE/sharehttpd" | awk '{print $5 " bytes"}'
