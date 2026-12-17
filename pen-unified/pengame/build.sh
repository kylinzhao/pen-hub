#!/bin/bash
# Build pengame for the TR205 pen (aarch64 Linux) on macOS using Apple clang +
# rust-lld, the way ../pentools/build.sh builds pentools: no target headers,
# no libc, no libm, no start files. The program brings the engine's arithmetic
# (pt_math.c), memory helpers (pt_libc.c), system calls (pt_sys.c), text
# helpers (pt_io.c) and entry point (pt_start.c), and its own everything else.
#
# pt_synth.c is not in the list on its own: its voices, its sine table and its
# pacer are static there, and pentools must stay byte for byte what it is, so
# pg_game.c compiles that source into itself. Every function and every datum
# is put in a section of its own and the linker drops what pengame does not
# reach (synth_run, metro_run, drone_run): the binary stays small for nothing
# is carried twice or unused.
#
# The same sources build on this Mac for the tests: tests/test_pengame.py runs
#   cc -DPT_HOST -O2 -Wall -Wextra -Werror pg_*.c ../pentools/pt_{libc,math,sys,io,start}.c -o pengame-host
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PENT="$HERE/../pentools"
LLD="${RUST_LLD:-$(find "$HOME/.rustup" -name "rust-lld" 2>/dev/null | head -1)}"
[ -x "$LLD" ] || { echo "rust-lld not found under ~/.rustup" >&2; exit 1; }
tmp="$(mktemp -d -t pengame-build)"
trap 'rm -rf "$tmp"' EXIT
FLAGS=(--target=aarch64-linux-gnu -nostdinc -DPT_PEN -ffreestanding -fno-builtin -fno-stack-protector
       -fno-ident -fno-math-errno -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections
       -Oz -Wall -Wextra)
for src in "$PENT"/pt_libc.c "$PENT"/pt_math.c "$PENT"/pt_sys.c "$PENT"/pt_io.c "$PENT"/pt_start.c \
           "$HERE"/pg_*.c; do
  clang "${FLAGS[@]}" -c "$src" -o "$tmp/$(basename "${src%.c}").o"
done
# -Oz, each function in its own section and stripped: the file must stay under
# the 49 KB that USB carries at once;
"$LLD" -flavor gnu -static --strip-all --gc-sections -e _start -o "$tmp/pengame" "$tmp"/*.o
mv -f "$tmp/pengame" "$HERE/pengame"
chmod 755 "$HERE/pengame"
file "$HERE/pengame"
ls -l "$HERE/pengame" | awk '{print $5 " bytes"}'
