#!/bin/sh
# capture_once.sh [capture|replay|stop] — on-pen helper for unified 识图朗读.
#
#   capture (default): lights the camera lamp, grabs 4 NV12 640x480 frames from
#     /dev/video1, turns the lamp off, POSTs the last frame to pen-hub's
#     /api/pen/read-photo, speaks the recognized text offline through
#     `vibewandd --tts-test` (which runs sgxserver_tts + aplay while /oem/bin/dicpen
#     is running), and prints the JSON reply for CapturePage.qml.
#   replay: re-speaks the last recognized text.
#   stop:   stops any active TTS playback.
set -u

VW_DIR=/userdata/vibewand
WORK=/tmp/vibewand-capture-once
DEVICE=/dev/video1
LED=/sys/class/leds/camera-led/brightness
LAMP=210
FRAME_BYTES=460800
TTS_BIN="$VW_DIR/vibewandd"
LAST_TEXT="$WORK/last.txt"

mkdir -p "$WORK" 2>/dev/null

stop_tts() {
    killall -q aplay 2>/dev/null || true
    for p in $(ps -ef | awk '$8 == "/userdata/vibewand/vibewandd" && $9 == "--tts-test" {print $2}'); do
        kill "$p" 2>/dev/null || true
    done
}

speak_async() {
    txt="$1"
    [ -n "$txt" ] || return 0
    [ -x "$TTS_BIN" ] || return 0
    stop_tts
    # Detach stdio so popen() in libqthook.so returns the JSON immediately while the pen speaks.
    "$TTS_BIN" --tts-test "$txt" >/dev/null 2>&1 </dev/null &
}

cmd="${1:-capture}"
case "$cmd" in
    stop)
        stop_tts
        printf '{"ok":true}\n'
        exit 0
        ;;
    replay)
        if [ -s "$LAST_TEXT" ]; then
            speak_async "$(cat "$LAST_TEXT")"
            printf '{"ok":true}\n'
        else
            printf '{"ok":false,"error":"empty"}\n'
        fi
        exit 0
        ;;
esac

cfg() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "$VW_DIR/config.json" 2>/dev/null | head -1; }

URL=$(cfg api_url)
TOKEN=$(cfg api_token)

lamp_was=$(cat "$LED" 2>/dev/null)
case "$lamp_was" in ''|*[!0-9]*) lamp_was=0 ;; esac
lamp_back() { echo "$lamp_was" >"$LED" 2>/dev/null; }
trap 'lamp_back' EXIT INT TERM HUP

rm -f "$WORK/frames" "$WORK/frame" "$WORK/reply"
echo "$LAMP" >"$LED" 2>/dev/null
v4l2-ctl -d "$DEVICE" --set-fmt-video=width=640,height=480,pixelformat=NV12 \
  --stream-mmap --stream-to="$WORK/frames" --stream-count=4 --stream-poll >/dev/null 2>&1
lamp_back

size=$(wc -c <"$WORK/frames" 2>/dev/null | tr -d ' ')
case "$size" in ''|*[!0-9]*) size=0 ;; esac
if [ "$size" -lt "$FRAME_BYTES" ]; then
    printf '{"ok":false,"text":"","error":"camera_failed"}\n'
    exit 0
fi

tail -c "$FRAME_BYTES" "$WORK/frames" >"$WORK/frame"
rm -f "$WORK/frames"

post_to() {
    target="$1"
    connect_s="$2"
    rm -f "$WORK/reply"
    code=$(curl -4 -s --connect-timeout "$connect_s" -m 15 \
      -o "$WORK/reply" -w '%{http_code}' \
      -H "Authorization: Bearer $TOKEN" \
      -H 'Content-Type: application/octet-stream' \
      -H 'Expect:' \
      --data-binary @"$WORK/frame" \
      "$target/api/pen/read-photo" 2>/dev/null)
    [ "$code" = "200" ] && [ -s "$WORK/reply" ]
}

if [ -n "$URL" ] && post_to "$URL" 3; then
    reply=$(cat "$WORK/reply")
    rm -f "$WORK/frame" "$WORK/reply"
    # Escape single quotes before handing the JSON to sqlite3 JSON1 (handles English apostrophes).
    esc=$(printf '%s' "$reply" | sed "s/'/''/g")
    text=$(sqlite3 :memory: "select case when json_extract('$esc', '\$.ok') = 1 then coalesce(json_extract('$esc', '\$.text'), '') else '' end" 2>/dev/null)
    if [ -n "$text" ]; then
        printf '%s' "$text" >"$LAST_TEXT"
        speak_async "$text"
    else
        speak_async "没有拍清楚，请再拍一次"
    fi
    printf '%s\n' "$reply"
else
    rm -f "$WORK/frame" "$WORK/reply"
    speak_async "没有连上家里服务器"
    printf '{"ok":false,"text":"","error":"offline"}\n'
fi
