#!/bin/bash
# tools/ui_preview/render_pen.sh PAGE OUT.png [LIT]
#
# The home screen drawn by the pen's own Qt 5.9.4, fonts and rasteriser, from
# the pen's RAM: nothing under /userdata is touched. The pen is not on the
# Mac's network, so everything goes over USB adb: each file is pushed on its
# own and kept under 49 KB (one bigger transfer wedges adbd until a replug),
# and the picture comes back in 32 KB pieces. A file already staged on the
# pen with the same bytes is not pushed again, so a second render takes
# seconds. Other sessions share the pen: before every adb call this waits for
# no other adb client to be running.
#
# Needs the pen awake on the cable. tools/pull_server.py is not needed.
set -uo pipefail

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
BUILD="/tmp/ui-preview-pen"
R=/tmp/ui-preview
PIECE=32768
PAGE="${1:?a page: 0 or 1}"
OUT="${2:?an output png}"
LIT="${3:-}"
WHICH="${4:-CastleHome.qml}"   # another page of pen-unified/, drawn instead of the home

sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }
quiet() { while pgrep -f '[p]latform-tools/adb -s' >/dev/null; do sleep 2; done; }
push() { # push <local> <remote>
    quiet
    "$ADB" -s "$SERIAL" push "$1" "$2" </dev/null >/dev/null 2>&1 || { echo "push failed: $1" >&2; exit 3; }
}
stage() { # stage <local> <remote>: only when the pen has not these bytes already
    if ! grep -q "^$(shasum -a 256 "$1" | cut -c1-64) $2\$" "$BUILD/on-pen.txt" 2>/dev/null; then
        push "$1" "$2"
        pushed=$((pushed + 1))
    fi
}

python3 "$HERE/prepare.py" "$BUILD" --fonts pen --page "$WHICH" >/dev/null
if [ "$WHICH" = "CastleHome.qml" ]; then
    printf 'import QtQuick 2.7\n\nShot { page: "unified/CastleHome.qml"; setup: "loader.item.page = %s%s"; saveTo: "%s/out.png" }\n' \
        "$PAGE" "${LIT:+; loader.item.lit = '$LIT'}" "$R" >"$BUILD/go.qml"
else
    # another page has no page to turn and no tile to light
    printf 'import QtQuick 2.7\n\nShot { page: "unified/%s"; setup: ""; saveTo: "%s/out.png" }\n' "$WHICH" "$R" >"$BUILD/go.qml"
fi

quiet
sh_ "rm -rf $R/out.png; mkdir -p $R/unified $R/stubs $R/assets/home" >/dev/null
sh_ "cd $R && find . -type f ! -name out.png | xargs sha256sum 2>/dev/null" | sed 's|  \./| |' >"$BUILD/on-pen.txt"
pushed=0
for f in "$BUILD/Shot.qml" "$BUILD/go.qml"; do stage "$f" "$R/$(basename "$f")"; done
for f in "$BUILD"/stubs/*; do stage "$f" "$R/stubs/$(basename "$f")"; done
for f in "$BUILD"/unified/*; do stage "$f" "$R/unified/$(basename "$f")"; done
for f in "$ROOT"/pen-ui/assets/home/*.png; do
    size=$(wc -c <"$f")
    [ "$size" -lt 49152 ] || { echo "$f is $size bytes: too big for one push" >&2; exit 3; }
    stage "$f" "$R/assets/home/$(basename "$f")"
done
stage "$ROOT/pen-ui/assets/boot-chime.mp3" "$R/assets/boot-chime.mp3"

quiet
echo "pen: $(sh_ "cd $R && QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QMLSCENE_DEVICE=softwarecontext timeout 15 /usr/bin/qmlscene go.qml 2>&1 | head -20; ls -la $R/out.png 2>&1" | tr '\n' ' ')"

quiet
size=$(sh_ "stat -c %s $R/out.png 2>/dev/null")
[ -n "${size:-}" ] || { echo "the pen drew no picture" >&2; exit 4; }
pieces=$(( (size + PIECE - 1) / PIECE ))
rm -f "$BUILD"/part*
i=0
while [ "$i" -lt "$pieces" ]; do
    quiet
    sh_ "dd if=$R/out.png bs=$PIECE skip=$i count=1 2>/dev/null > $R/part" >/dev/null
    "$ADB" -s "$SERIAL" pull "$R/part" "$BUILD/part$i" </dev/null >/dev/null || { echo "pull $i failed" >&2; exit 3; }
    i=$((i + 1))
done
cat "$BUILD"/part* >"$OUT"
# Qt 5.9's software scenegraph writes grabToImage PNGs upside down.
sips -f vertical "$OUT" >/dev/null 2>&1 || true
echo "saved $OUT ($(wc -c <"$OUT" | tr -d ' ') bytes, $pieces pieces, $pushed files pushed)"
uv run --offline --project "$ROOT" --with pillow python "$HERE/blowup.py" "$OUT" 4
