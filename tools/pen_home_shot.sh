#!/bin/bash
# pen_home_shot.sh OUT-PREFIX QML — the castle home's pages, drawn by the pen's own Qt.
#
# The pen's screen is composited by Weston on the GPU, so there is no framebuffer
# to read (tools/pen_render.sh says more, and needs the pen and this Mac on one
# network). This one needs only the cable. The home is staged in the pen's RAM
# beside stubs for the stock app's singletons: its four qrc: imports point at
# them, and its two lowercase context properties (globalManager, wifiManager)
# become singletons of the same name in capitals. qmlscene draws three states
# off screen, and each picture comes back in 32 KB pieces, because adb on this
# pen wedges on one pull over about 50 KB.
#
#   tools/pen_home_shot.sh /tmp/home pen-batches/unified-1/CastleHome.qml
#
# writes OUT-PREFIX-page1.png, OUT-PREFIX-page2.png and OUT-PREFIX-drag.png
# (the first page carried 80 pixels along, the second one coming in), each
# 640×340, and prints whatever Qt prints. What it shows: the layout with the
# pen's font and Qt 5.9.4, and a binding that fails. What it cannot show: a
# tap, the stock page stack, and the stock app's own rendering on the GPU.
set -u

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
HERE="$(cd "$(dirname "$0")" && pwd)"
STUBS="$HERE/home_stubs"
PEN=/tmp/home-shot

OUT="${1:?an output path prefix}"
QML="${2:?the QML file of the home}"
[ -f "$QML" ] || { echo "no such file: $QML" >&2; exit 1; }
[ -f "$STUBS/qmldir" ] || { echo "no stubs in $STUBS" >&2; exit 1; }
# adb reads nothing from stdin, so this script is safe inside a `while read` loop.
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }
die() { echo "$*" >&2; exit 1; }

SCRATCH=$(mktemp -d -t pen_home_shot); trap 'rm -rf "$SCRATCH"' EXIT
mkdir -p "$SCRATCH/unified/stubs"
# The home as the stock app would load it, with the singletons it cannot have here.
sed -e 's|^import "qrc:/[^"]*"|import "stubs"|' \
    -e 's/globalManager\./GlobalManager./g' -e 's/wifiManager\./WifiManager./g' "$QML" >"$SCRATCH/unified/Page.qml"
grep -q 'import "stubs"' "$SCRATCH/unified/Page.qml" || die "no qrc import was rewritten in $QML"
cp "$STUBS"/*.qml "$STUBS/qmldir" "$SCRATCH/unified/stubs/"
for state in 1 2 drag; do
  case "$state" in
    1) set_up="" ;;
    2) set_up="loader.item.page = 1" ;;
    drag) set_up="loader.item.dragging = true; loader.item.dragX = 80" ;;
  esac
  cat >"$SCRATCH/unified/go-$state.qml" <<EOF
import QtQuick 2.7

Item {
    width: 320
    height: 170

    Loader {
        id: loader
        anchors.fill: parent
        source: "Page.qml"
    }

    Component.onCompleted: { $set_up }

    // The page turn takes 160 ms; this waits for it and one frame more.
    Timer {
        interval: 700
        running: true
        onTriggered: loader.item.grabToImage(function(result) {
            result.saveToFile("$PEN/out-$state.png")
            Qt.quit()
        }, Qt.size(640, 340))
    }
}
EOF
done

sh_ "rm -rf $PEN; mkdir -p $PEN/unified/stubs || exit 3" >/dev/null
for f in Page.qml stubs/qmldir stubs/AppTheme.qml stubs/PenSettings.qml stubs/GlobalManager.qml \
    stubs/WifiManager.qml go-1.qml go-2.qml go-drag.qml; do
  "$ADB" -s "$SERIAL" push "$SCRATCH/unified/$f" "$PEN/unified/$f" </dev/null >/dev/null 2>&1 \
    || die "could not stage $f in the pen's RAM"
done
# The castle's art lies beside unified/ on the pen; here it is a link to it.
sh_ "ln -sfn /userdata/vibewand/assets $PEN/assets" >/dev/null

for state in 1 2 drag; do
  echo "--- Qt, state $state ---"
  sh_ "cd $PEN/unified && QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QMLSCENE_DEVICE=softwarecontext timeout 15 /usr/bin/qmlscene go-$state.qml 2>&1 | grep -v '^$' | head -20"
  size=$(sh_ "[ -f $PEN/out-$state.png ] && wc -c <$PEN/out-$state.png" | tr -d ' ')
  [ -n "$size" ] && [ "$size" -gt 0 ] || { echo "no picture for state $state: nothing to show" >&2; continue; }
  pieces=$(( (size + 32767) / 32768 ))
  : >"$SCRATCH/$state.png"
  for i in $(seq 0 $((pieces - 1))); do
    sh_ "dd if=$PEN/out-$state.png of=$PEN/piece bs=32768 skip=$i count=1 2>/dev/null" >/dev/null
    "$ADB" -s "$SERIAL" pull "$PEN/piece" "$SCRATCH/piece" </dev/null >/dev/null 2>&1 \
      || die "piece $i of the picture did not come over the cable"
    cat "$SCRATCH/piece" >>"$SCRATCH/$state.png"
  done
  got=$(wc -c <"$SCRATCH/$state.png" | tr -d ' ')
  [ "$got" = "$size" ] || die "the picture for $state arrived as $got of $size bytes"
  # Qt 5.9's software scenegraph writes grabToImage PNGs upside down (Y-flipped).
  cp "$SCRATCH/$state.png" "$OUT-$state.png"
  sips -f vertical "$OUT-$state.png" >/dev/null 2>&1 || true
  echo "saved $OUT-$state.png ($size bytes, $pieces pieces)"
done
sh_ "rm -rf $PEN" >/dev/null
