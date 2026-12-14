#!/bin/bash
# pen_render.sh QML OUT.png ["javascript"] — a picture of a page of the pen's UI.
#
# The pen's screen is composited by Weston on the GPU, so /dev/fb0 holds zeros
# and the display buffer cannot be read: there is no framebuffer screenshot on
# this pen. This renders the page with the pen's own Qt Quick on the off-screen
# platform (same fonts, same layout, software raster instead of the GPU), then
# the page grabs itself and POSTs the PNG to pull_server.py.
#
#   tools/pen_render.sh pen-ui/Main.qml /tmp/home.png
#   tools/pen_render.sh pen-ui/Main.qml /tmp/chat.png 'loader.item.page = "chat"'
#   tools/pen_render.sh pen-ui/Main.qml /tmp/thinking.png \
#     'loader.item.setDemoState("chat-thinking", 4500)'
#
# The javascript runs in Shot.qml's scope just before the grab; `loader.item`
# is the page. The pen uses RAM only, and pulls the three files over Wi-Fi from
# python3 -m http.server on port 9073. A page that needs the hub only comes
# alive with the pen in wand mode: it talks to the daemon's WebSocket like the
# real screen does. A page that loads pictures from an assets/ directory beside
# its QML file gets that directory staged and fetched too, as assets/<name>.
set -u

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
HERE="$(cd "$(dirname "$0")" && pwd)"
SERVE="${SERVE:-/tmp/pen-lane/serve}"
PULL_PORT="${PULL_PORT:-9072}"
PULL_DIR="${PULL_DIR:-/tmp/pen-lane/pull}"

QML="${1:?a QML file}"
OUT="${2:?output png}"
JS="${3:-}"
[ -f "$QML" ] || { echo "no such file: $QML" >&2; exit 1; }
MAC_IP=$(ipconfig getifaddr en0 2>/dev/null)
[ -n "$MAC_IP" ] || { echo "cannot determine Mac IP" >&2; exit 2; }
lsof -nP -iTCP:9073 -sTCP:LISTEN >/dev/null 2>&1 || { echo "nothing serves on 9073" >&2; exit 2; }
lsof -nP -iTCP:"$PULL_PORT" -sTCP:LISTEN >/dev/null 2>&1 || { echo "start tools/pull_server.py first" >&2; exit 2; }
rm -f "$PULL_DIR/render.png"
# adb reads nothing from stdin, so this script is safe inside a `while read` loop.
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }

serve="$SERVE/pen-render"
rm -rf "${serve:?}"; mkdir -p "$serve"
cp "$QML" "$serve/Page.qml"
cp "$HERE/Shot.qml" "$serve/Shot.qml"
printf 'import QtQuick 2.7\n\nShot { setup: "%s"; saveTo: "/tmp/pen-render/out.png" }\n' \
  "$(printf '%s' "$JS" | sed 's/\\/\\\\/g; s/"/\\"/g')" >"$serve/go.qml"

asset_names=""
qml_dir="$(cd "$(dirname "$QML")" && pwd)"
if [ -d "$qml_dir/assets" ]; then
  mkdir -p "$serve/assets"
  for a in "$qml_dir/assets"/*.png; do
    [ -f "$a" ] || continue
    bn="$(basename "$a")"
    cp "$a" "$serve/assets/$bn"
    asset_names="$asset_names $bn"
  done
fi

out=$(sh_ "r=/tmp/pen-render; rm -rf \$r; mkdir -p \$r || exit 3
fetch() {
  ping -c 1 -W 1 192.168.50.1 >/dev/null 2>&1
  n=0; until curl -4 -fsS -m 30 -o \"\$2\" \"\$1\"; do n=\$((n + 1)); [ \$n -lt 4 ] || return 1; sleep \$((n * 2)); done
}
for f in Page.qml Shot.qml go.qml; do
  fetch \"http://$MAC_IP:9073/pen-render/\$f\" \$r/\$f || { echo \"fetch \$f failed\"; exit 3; }
done
if [ -n \"$asset_names\" ]; then
  mkdir -p \$r/assets || exit 3
  for a in $asset_names; do
    fetch \"http://$MAC_IP:9073/pen-render/assets/\$a\" \$r/assets/\$a || { echo \"fetch assets/\$a failed\"; exit 3; }
  done
fi
cd \$r && QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QMLSCENE_DEVICE=softwarecontext timeout 12 /usr/bin/qmlscene go.qml 2>&1 | head -20
[ -s \$r/out.png ] && curl -4 -fsS -m 30 --data-binary @\$r/out.png \"http://$MAC_IP:$PULL_PORT/render.png\" >/dev/null
rm -rf \$r; echo PEN-RENDER-DONE; exit")
printf '%s\n' "$out" | grep -vx "PEN-RENDER-DONE"
printf '%s\n' "$out" | grep -qx "PEN-RENDER-DONE" || { echo "the pen did not finish the render" >&2; exit 4; }
[ -s "$PULL_DIR/render.png" ] || { echo "no picture arrived" >&2; exit 5; }
cp "$PULL_DIR/render.png" "$OUT" && rm -f "$PULL_DIR/render.png"
# Qt 5.9's software scenegraph writes grabToImage PNGs upside down (Y-flipped).
sips -f vertical "$OUT" >/dev/null 2>&1 || true
echo "saved $OUT ($(wc -c <"$OUT" | tr -d ' ') bytes)"
