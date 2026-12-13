#!/bin/bash
# pen_capture.sh OUT_DIR [shots] [gap_seconds] — burst-capture what the pen's camera sees.
#
# For measuring the camera's field of view on real printed text (brief N8, R10).
# Wand mode only: in stock mode the factory app owns the camera. Each shot takes
# four frames from the second camera output and keeps the last (NV12, 640×480,
# 460,800 bytes), the way the first session measured it. The pen uses RAM only;
# frames reach the Mac over Wi-Fi through pull_server.py (port 9072).
#
#   python3 tools/pull_server.py /tmp/pen-lane/pull 9072      # start this first
#   tools/pen_capture.sh /tmp/pen-lane/n8 6 0.5
set -u

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
PULL_PORT="${PULL_PORT:-9072}"
PULL_DIR="${PULL_DIR:-/tmp/pen-lane/pull}"

OUT="${1:?output directory}"
SHOTS="${2:-6}"
GAP="${3:-0.5}"
MAC_IP=$(ipconfig getifaddr en0 2>/dev/null)
[ -n "$MAC_IP" ] || { echo "cannot determine Mac IP" >&2; exit 2; }
# adb reads nothing from stdin; the script ends with `exit`.
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }

out=$(sh_ "W=/tmp/vibewand-n8; rm -rf \$W; mkdir -p \$W || exit 3; i=0
while [ \$i -lt $SHOTS ]; do
  t0=\$(cut -d' ' -f1 /proc/uptime)
  v4l2-ctl -d /dev/video1 --set-fmt-video=width=640,height=480,pixelformat=NV12 --stream-mmap --stream-to=\$W/f.nv12 --stream-count=4 --stream-poll >/dev/null 2>&1
  t1=\$(cut -d' ' -f1 /proc/uptime)
  tail -c 460800 \$W/f.nv12 >\$W/\$i.nv12
  curl -s -m 20 --data-binary @\$W/\$i.nv12 http://$MAC_IP:$PULL_PORT/n8-\$i.nv12 >/dev/null
  echo \"shot \$i uptime=\$t0 capture_hundredths=\$(echo \"(\$t1 - \$t0) * 100\" | bc 2>/dev/null || echo ?)\"
  i=\$((i + 1)); sleep $GAP
done
rm -rf \$W; echo CAPTURE-DONE; exit")
printf '%s\n' "$out"
printf '%s\n' "$out" | grep -qx "CAPTURE-DONE" || { echo "the pen did not finish the burst" >&2; exit 4; }

mkdir -p "$OUT"
i=0
while [ "$i" -lt "$SHOTS" ]; do
  [ -f "$PULL_DIR/n8-$i.nv12" ] && cp "$PULL_DIR/n8-$i.nv12" "$OUT/$(date +%H%M%S)-$i.nv12" || { echo "no frame $i arrived" >&2; exit 5; }
  i=$((i + 1))
done
echo "saved $SHOTS frame(s) in $OUT; view one with: python3 tools/fb2png.py ... or convert NV12 to PNG"
