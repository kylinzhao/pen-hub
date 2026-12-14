#!/bin/sh
# capture_helper.sh — take the photo the hub asks for when the child taps 识图朗读.
#
# The pen daemon carries no picture to the hub, so this asks the hub's door for
# work and brings the photo itself:
#
#   GET  /api/pen/capture/wait   held until a photo is wanted, then {"id": "..."};
#                                204 when none came
#   POST /api/pen/capture/<id>   the frame; the hub answers with what it read in it
#
# A photo is the last of four frames from the camera's second output, NV12
# 640×480, 460,800 bytes, taken with the lamp on: with it off a frame is nearly
# black. api_url and api_token come from config.json, as in sync_lookups.sh.
#
# The wrapper starts this once per wand session and never waits on it. It exits
# at once when the config has no api_url or api_token. Nothing here can stop the
# wrapper: it reads no input, it sends no signal but to the child it started,
# and it leaves the wrapper's files alone. When the network, the camera or the
# hub fails it sleeps two seconds and polls again.
set -u

exec </dev/null

VW_DIR=/userdata/vibewand
WORK=/tmp/vibewand-capture
DEVICE=/dev/video1
LED=/sys/class/leds/camera-led/brightness
# The level vibe-coding-wand's pen-mouse lights this lamp at (pen-mouse/README.md).
LAMP=210
FRAME_BYTES=460800

log() { echo "[$(date '+%F %T')] $*"; }
cfg() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "$VW_DIR/config.json" 2>/dev/null | head -1; }

URL=$(cfg api_url)
TOKEN=$(cfg api_token)
[ -n "$URL" ] && [ -n "$TOKEN" ] || exit 0
mkdir -p "$WORK" 2>/dev/null

lamp_was=""
child=""

lamp() { echo "$1" >"$LED" 2>/dev/null; }
# The lamp goes back to what it was before a capture, and only once.
lamp_back() {
    [ -n "$lamp_was" ] || return 0
    lamp "$lamp_was"
    lamp_was=""
}
stop() {
    lamp_back
    [ -n "$child" ] && kill "$child" 2>/dev/null
    exit 0
}
trap 'stop' INT TERM HUP
trap 'lamp_back' EXIT

# Run one command and answer its exit status. In the foreground a signal would
# not be handled until the command ended, and a poll can last half a minute.
run() {
    "$@" &
    child=$!
    wait "$child"
}

while :; do
    run wget -q -T 40 -O "$WORK/asked" --header "Authorization: Bearer $TOKEN" "$URL/api/pen/capture/wait"
    answered=$?
    id=
    [ "$answered" = "0" ] && id=$(sed -n 's/.*"id": *"\([0-9a-f]*\)".*/\1/p' "$WORK/asked" 2>/dev/null)
    if [ -z "$id" ]; then
        # 204 says nothing is wanted, so ask again at once. A poll that failed waits.
        [ "$answered" = "0" ] || sleep 2
        continue
    fi

    # No file from an earlier photo: a capture that fails must not post that one.
    rm -f "$WORK/frames"
    lamp_was=$(cat "$LED" 2>/dev/null)
    case "$lamp_was" in ''|*[!0-9]*) lamp_was=0 ;; esac
    lamp "$LAMP"
    run v4l2-ctl -d "$DEVICE" --set-fmt-video=width=640,height=480,pixelformat=NV12 --stream-mmap --stream-to="$WORK/frames" --stream-count=4 --stream-poll
    lamp_back
    size=$(wc -c <"$WORK/frames" 2>/dev/null | tr -d ' ')
    case "$size" in ''|*[!0-9]*) size=0 ;; esac
    if [ "$size" -lt "$FRAME_BYTES" ]; then
        log "capture $id: the camera gave $size bytes"
        sleep 2
        continue
    fi
    tail -c "$FRAME_BYTES" "$WORK/frames" >"$WORK/frame"
    rm -f "$WORK/frames"

    # curl waits a second for a "100 Continue" that the hub never sends: no Expect header.
    rm -f "$WORK/reply" "$WORK/code"
    run curl -4 -s -m 30 -o "$WORK/reply" -w '%{http_code}' -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/octet-stream' -H 'Expect:' --data-binary @"$WORK/frame" "$URL/api/pen/capture/$id" >"$WORK/code"
    code=$(cat "$WORK/code" 2>/dev/null)
    log "capture $id: $FRAME_BYTES bytes, http ${code:-000} $(head -c 100 "$WORK/reply" 2>/dev/null)"
    rm -f "$WORK/frame"
done
