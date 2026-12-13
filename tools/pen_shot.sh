#!/bin/bash
# pen_shot.sh OUT.png — a screenshot of the TR205 screen, read from /dev/fb0.
#
# Nothing is written on the pen. The dump is gzipped on the pen first and its
# size is checked before anything crosses USB: a picture under 30 KB gzipped
# (40 KB as base64) comes back over adb, anything larger goes over Wi‑Fi to
# pull_server.py, because adb wedges on transfers over about 50 KB.
#
#   pen_shot.sh OUT.png [rotate]        ROTATE=0|90|180|270, default $ROTATE or 270
#   ROTATE=90 pen_shot.sh out.png
set -u

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
PULL_PORT="${PULL_PORT:-9072}"
PULL_DIR="${PULL_DIR:-/tmp/pen-lane/pull}"   # pull_server.py's directory
FB_BYTES=217600
ADB_LIMIT_GZ="${ADB_LIMIT_GZ:-30000}"
HERE="$(cd "$(dirname "$0")" && pwd)"

OUT="$1"
ROTATE="${2:-${ROTATE:-270}}"
# adb reads nothing from stdin, so this script is safe inside a `while read` loop
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }
log() { echo "[$(date '+%H:%M:%S')] $*"; }

TMP="$(mktemp -d -t pen_shot)"
trap 'rm -rf "$TMP"' EXIT

gz_size=$(sh_ "dd if=/dev/fb0 bs=$FB_BYTES count=1 2>/dev/null | gzip -9 | wc -c" | tr -d ' ')
case "$gz_size" in ''|*[!0-9]*) echo "cannot read /dev/fb0 on the pen: $gz_size" >&2; exit 2 ;; esac

if [ "$gz_size" -le "$ADB_LIMIT_GZ" ]; then
  sh_ "dd if=/dev/fb0 bs=$FB_BYTES count=1 2>/dev/null | gzip -9 | base64" | tr -d '\n' | base64 -d >"$TMP/fb.gz"
  route="adb"
else
  MAC_IP=$(ipconfig getifaddr en0 2>/dev/null)
  [ -n "$MAC_IP" ] || { echo "cannot determine Mac IP" >&2; exit 2; }
  remote_sha=$(sh_ "curl -s -m 20 --data-binary @/dev/fb0 http://$MAC_IP:$PULL_PORT/fb0.raw" | tr -d '\n')
  case "$remote_sha" in
    ""|\<*) echo "pull_server.py is not answering on $PULL_PORT: $remote_sha" >&2; exit 4 ;;
  esac
  [ -f "$PULL_DIR/fb0.raw" ] || { echo "start pull_server.py first: python3 tools/pull_server.py $PULL_DIR $PULL_PORT" >&2; exit 4; }
  cp "$PULL_DIR/fb0.raw" "$TMP/fb.raw"
  got_sha=$(shasum -a 256 "$TMP/fb.raw" | cut -d' ' -f1)
  [ "$got_sha" = "${remote_sha%% *}" ] || { echo "screenshot changed on the way: $remote_sha vs $got_sha" >&2; exit 3; }
  route="wifi"
fi

if [ "$route" = "adb" ]; then
  gunzip -c "$TMP/fb.gz" >"$TMP/fb.raw"
fi
# A whole-device read is rounded up to page boundaries (221,184 bytes measured);
# the picture is always the first FB_BYTES.
got_bytes=$(wc -c <"$TMP/fb.raw" | tr -d ' ')
[ "$got_bytes" -ge "$FB_BYTES" ] || { echo "framebuffer dump is $got_bytes bytes, expected $FB_BYTES" >&2; exit 3; }
head -c "$FB_BYTES" "$TMP/fb.raw" >"$TMP/fb.first" && mv "$TMP/fb.first" "$TMP/fb.raw"
python3 "$HERE/fb2png.py" "$TMP/fb.raw" "$OUT" --rotate "$ROTATE"
log "saved $OUT ($route, $gz_size bytes gzipped)"
