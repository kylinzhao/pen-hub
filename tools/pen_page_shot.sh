#!/bin/bash
# pen_page_shot.sh OUT.png QML ["javascript"] — one of our pages, drawn by the pen's own Qt.
#
# Needs only the cable. The page is staged in the pen's RAM with the *.qml and
# *.js files that lie beside it, and with stubs for the stock app's singletons
# in tools/home_stubs: their qrc: imports point at the stubs, and the lowercase
# context properties (globalManager, wifiManager, ttsManager, configManager,
# devManager) become singletons of the same name in capitals. qmlscene draws
# one state off screen, after running the javascript, if there is any, in the
# root's scope where `loader.item` is the page; the picture comes back in 32 KB
# pieces, because adb on this pen wedges on one pull over about 50 KB.
#
#   tools/pen_page_shot.sh /tmp/cap.png pen-unified/CapturePage.qml \
#       'loader.item.resultText = "小猫在花园里追蝴蝶。"; loader.item.headline = "我读到的是"'
#
# writes OUT.png, 640×340, and prints whatever Qt prints. What it shows: the
# layout with the pen's font and Qt 5.9.4, and a binding that fails. What it
# cannot show: a tap, the stock page stack, and the stock app's own rendering.
set -u

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
HERE="$(cd "$(dirname "$0")" && pwd)"
STUBS="$HERE/home_stubs"
PEN=/tmp/page-shot

OUT="${1:?an output png}"
QML="${2:?the QML file of the page}"
JS="${3:-}"
[ -f "$QML" ] || { echo "no such file: $QML" >&2; exit 1; }
[ -f "$STUBS/qmldir" ] || { echo "no stubs in $STUBS" >&2; exit 1; }
# adb reads nothing from stdin, so this script is safe inside a `while read` loop.
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }
die() { echo "$*" >&2; exit 1; }

SCRATCH=$(mktemp -d -t pen_page_shot); trap 'rm -rf "$SCRATCH"' EXIT
mkdir -p "$SCRATCH/unified/stubs"
# Every file as the stock app would load it, with the singletons it cannot have here.
qml_dir="$(cd "$(dirname "$QML")" && pwd)"
for sibling in "$qml_dir"/*.qml "$qml_dir"/*.js; do
  sed -e 's|^import "qrc:/[^"]*"|import "stubs"|' \
      -e 's/globalManager/GlobalManager/g' -e 's/wifiManager/WifiManager/g' \
      -e 's/ttsManager/TtsManager/g' -e 's/configManager/ConfigManager/g' \
      -e 's/devManager/DevManager/g' "$sibling" >"$SCRATCH/unified/$(basename "$sibling")"
done
mv "$SCRATCH/unified/$(basename "$QML")" "$SCRATCH/unified/Page.qml"
grep -q 'import "stubs"' "$SCRATCH/unified/Page.qml" || die "no qrc import was rewritten in $QML"
cp "$STUBS"/*.qml "$STUBS/qmldir" "$SCRATCH/unified/stubs/"
JS_ONE_LINE="$(printf '%s' "$JS" | tr '\n' ' ')"
cat >"$SCRATCH/unified/go.qml" <<GO
import QtQuick 2.7

Item {
    width: 320
    height: 170

    Loader {
        id: loader
        anchors.fill: parent
        source: "Page.qml"
    }

    // The state the picture is to show, once the page is there.
    Timer {
        interval: 300
        running: true
        onTriggered: { $JS_ONE_LINE }
    }

    // One moment more for the bindings and the picture, then the page grabs itself.
    Timer {
        interval: 900
        running: true
        onTriggered: loader.item.grabToImage(function(result) {
            result.saveToFile("$PEN/out.png")
            Qt.quit()
        }, Qt.size(640, 340))
    }
}
GO

sh_ "rm -rf $PEN; mkdir -p $PEN/unified/stubs || exit 3" >/dev/null
for f in "$SCRATCH"/unified/*.qml "$SCRATCH"/unified/*.js; do
  "$ADB" -s "$SERIAL" push "$f" "$PEN/unified/$(basename "$f")" </dev/null >/dev/null 2>&1 \
    || die "could not stage $(basename "$f") in the pen's RAM"
done
for f in "$STUBS"/*.qml "$STUBS/qmldir"; do
  "$ADB" -s "$SERIAL" push "$f" "$PEN/unified/stubs/$(basename "$f")" </dev/null >/dev/null 2>&1 \
    || die "could not stage $(basename "$f") in the pen's RAM"
done
# The JSON tables under data/ and games/ beside the page, each under the 49 KB of one push.
for d in data games; do
  [ -d "$qml_dir/$d" ] || continue
  sh_ "mkdir -p $PEN/unified/$d" >/dev/null
  for f in "$qml_dir/$d"/*.json; do
    [ -f "$f" ] || continue
    [ "$(wc -c <"$f")" -le 49152 ] || continue
    "$ADB" -s "$SERIAL" push "$f" "$PEN/unified/$d/$(basename "$f")" </dev/null >/dev/null 2>&1 \
      || die "could not stage $d/$(basename "$f") in the pen's RAM"
  done
done

echo "--- Qt ---"
sh_ "cd $PEN/unified && QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QMLSCENE_DEVICE=softwarecontext timeout 15 /usr/bin/qmlscene go.qml 2>&1 | grep -v '^\$'"
size=$(sh_ "[ -f $PEN/out.png ] && wc -c <$PEN/out.png" | tr -d ' ')
[ -n "$size" ] && [ "$size" -gt 0 ] || die "no picture: nothing to show"
pieces=$(( (size + 32767) / 32768 ))
: >"$SCRATCH/page.png"
for i in $(seq 0 $((pieces - 1))); do
  sh_ "dd if=$PEN/out.png of=$PEN/piece bs=32768 skip=$i count=1 2>/dev/null" >/dev/null
  "$ADB" -s "$SERIAL" pull "$PEN/piece" "$SCRATCH/piece" </dev/null >/dev/null 2>&1 \
    || die "piece $i of the picture did not come over the cable"
  cat "$SCRATCH/piece" >>"$SCRATCH/page.png"
done
got=$(wc -c <"$SCRATCH/page.png" | tr -d ' ')
[ "$got" = "$size" ] || die "the picture arrived as $got of $size bytes"
# Qt 5.9's software scenegraph writes grabToImage PNGs upside down (Y-flipped).
cp "$SCRATCH/page.png" "$OUT"
sips -f vertical "$OUT" >/dev/null 2>&1 || true
echo "saved $OUT ($size bytes, $pieces pieces)"
sh_ "rm -rf $PEN" >/dev/null
