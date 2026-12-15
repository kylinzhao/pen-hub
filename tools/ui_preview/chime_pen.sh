#!/bin/bash
# tools/ui_preview/chime_pen.sh
#
# The home's melody on the pen, from its RAM: the home is staged as render_pen.sh
# stages it, with the melody beside its pictures, and ChimeProbe.qml loads it and
# prints the state of its Audio element twice a second. What it shows: that the
# page starts the melody when it stands, and that the pen's QtMultimedia carries
# it to its end. What it cannot show: loudness. At volume zero the pen's speaker
# stays shut through all of it, and this script leaves the volume as it finds it.
set -uo pipefail

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
BUILD="/tmp/ui-chime-pen"
R=/tmp/ui-chime
LOOK="${1:-$(sed -n 's/^    property string look: "\([a-z]*\)".*/\1/p' "$ROOT/pen-unified/CastleHome.qml" | head -1)}"

sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }
quiet() { while pgrep -f '[p]latform-tools/adb -s' >/dev/null; do sleep 2; done; }
push() {
    quiet
    "$ADB" -s "$SERIAL" push "$1" "$2" </dev/null >/dev/null 2>&1 || { echo "push failed: $1" >&2; exit 3; }
}

python3 "$HERE/prepare.py" "$BUILD" --fonts pen >/dev/null
quiet
sh_ "rm -rf $R; mkdir -p $R/unified $R/stubs $R/assets/spells/$LOOK" >/dev/null
push "$HERE/ChimeProbe.qml" "$R/ChimeProbe.qml"
for f in "$BUILD"/stubs/*; do push "$f" "$R/stubs/$(basename "$f")"; done
for f in "$BUILD"/unified/*; do push "$f" "$R/unified/$(basename "$f")"; done
push "$ROOT/pen-ui/assets/boot-chime.mp3" "$R/assets/boot-chime.mp3"
for f in "$ROOT/pen-ui/assets/spells/$LOOK"/*.png; do
    push "$f" "$R/assets/spells/$LOOK/$(basename "$f")"
done
quiet
echo "pen clock at the run: $(sh_ "date +%s")"
sh_ "cd $R && QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QMLSCENE_DEVICE=softwarecontext timeout 25 /usr/bin/qmlscene ChimeProbe.qml 2>&1 | grep -v createPlatformOpenGLContext; echo \"exit \$?\"; head -1 /proc/asound/card0/pcm0p/sub0/status"
quiet
sh_ "rm -rf $R" >/dev/null
