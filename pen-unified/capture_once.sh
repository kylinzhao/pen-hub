#!/bin/sh
# capture_once.sh [capture|replay|stop|read-file <imgpath>] — on-pen 识图朗读 helper.
#
#   At home (192.168.50.203 reachable): takes 4 NV12 640x480 frames from /dev/video1
#     and POSTs the last frame to pen-hub /api/pen/read-photo (macOS Vision on 203).
#   Away from home (203 unreachable, GLM_API_KEY in cloud.env): captures a JPEG
#     directly with gst-launch-1.0 jpegenc (~1 s, ~40 KB) and calls GLM Vision
#     (glm-4.6v on open.bigmodel.cn/api/paas/v4/chat/completions) directly over Wi-Fi.
#   Speaks the recognized text offline through `vibewandd --tts-test` (sgxserver_tts
#   + aplay) and prints one line of JSON for CapturePage.qml.
set -u

VW_DIR=/userdata/vibewand
UNIFIED="$(cd "$(dirname "$0")" && pwd)"
WORK=/tmp/vibewand-capture-once
DEVICE=/dev/video1
LED=/sys/class/leds/camera-led/brightness
LAMP=210
FRAME_BYTES=460800
TTS_BIN="$VW_DIR/vibewandd"
LAST_TEXT="$WORK/last.txt"
CLOUD_ENV="${PEN_HUB_CLOUD_ENV:-$VW_DIR/cloud.env}"

mkdir -p "$WORK" 2>/dev/null

# Optional cloud credentials (mode 600 on pen, never in git).
GLM_API_KEY=""
GLM_VISION_MODEL="glm-4.6v"
if [ -r "$CLOUD_ENV" ]; then
    . "$CLOUD_ENV"
fi

stop_tts() {
    killall -q aplay 2>/dev/null || true
    for p in $(ps -ef | awk '$9 == "--tts-test" || $10 ~ /speak_once[.]sh$/ {print $2}'); do
        kill "$p" 2>/dev/null || true
    done
}

speak_async() {
    txt="$1"
    [ -n "$txt" ] || return 0
    [ -x "$UNIFIED/speak_once.sh" ] || return 0
    stop_tts
    "$UNIFIED/speak_once.sh" "$txt" >/dev/null 2>&1 </dev/null &
}

emit_json() {
    ok_flag="$1"
    txt_file="$2"
    err_str="$3"
    src_str="$4"
    sqlite3 :memory: "select json_object('ok', case when $ok_flag = 1 then json('true') else json('false') end, 'text', trim(coalesce(cast(readfile('$txt_file') as text), ''), ' ' || char(10) || char(13)), 'error', '$err_str', 'source', '$src_str')"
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

read_with_glm_image() {
    img_path="$1"
    mime="$2"
    [ -n "$GLM_API_KEY" ] || return 1
    [ -s "$img_path" ] || return 1
    base64 -w 0 "$img_path" >"$WORK/img.b64" 2>/dev/null || return 1
    sqlite3 :memory: >"$WORK/glm_req.json" "select json_object(
        'model', '$GLM_VISION_MODEL',
        'max_tokens', 160,
        'messages', json_array(
            json_object(
                'role', 'user',
                'content', json_array(
                    json_object('type', 'image_url', 'image_url', json_object('url', 'data:$mime;base64,' || cast(readfile('$WORK/img.b64') as text))),
                    json_object('type', 'text', 'text', '只输出图片里能看清的印刷文字，保持原样，不要解释，不要加标点以外的说明。如果没有任何可读文字，只输出空。')
                )
            )
        )
    )" || return 1
    rm -f "$WORK/img.b64" "$WORK/glm_resp.json"
    code=$(curl -4 -s --connect-timeout 6 -m 25 \
      -o "$WORK/glm_resp.json" -w '%{http_code}' \
      -H "Authorization: Bearer $GLM_API_KEY" \
      -H 'Content-Type: application/json' \
      -H 'Expect:' \
      --data-binary @"$WORK/glm_req.json" \
      "https://open.bigmodel.cn/api/paas/v4/chat/completions" 2>/dev/null)
    rm -f "$WORK/glm_req.json"
    [ "$code" = "200" ] && [ -s "$WORK/glm_resp.json" ] || return 1
    sqlite3 :memory: "select substr(trim(replace(replace(coalesce(json_extract(cast(readfile('$WORK/glm_resp.json') as text), '\$.choices[0].message.content'), ''), char(10), ' '), char(13), '')), 1, 140)" >"$WORK/text.txt" 2>/dev/null
    rm -f "$WORK/glm_resp.json"
    return 0
}

if [ "$cmd" = "read-file" ]; then
    img="${2:-}"
    case "$img" in *.png) mime="image/png" ;; *) mime="image/jpeg" ;; esac
    : >"$WORK/text.txt"
    if read_with_glm_image "$img" "$mime"; then
        txt=$(cat "$WORK/text.txt")
        if [ "${#txt}" -ge 2 ] && [ "$txt" != "空" ]; then
            printf '%s' "$txt" >"$LAST_TEXT"
            speak_async "$txt"
            emit_json 1 "$WORK/text.txt" "" "glm"
        else
            : >"$WORK/text.txt"
            speak_async "没有拍清楚，请再拍一次"
            emit_json 0 "$WORK/text.txt" "empty" "glm"
        fi
    else
        : >"$WORK/text.txt"
        emit_json 0 "$WORK/text.txt" "offline" "glm"
    fi
    exit 0
fi

# Decide whether home hub is reachable right now (1 s probe).
hub_up=0
if [ -n "$URL" ]; then
    hcode=$(curl -4 -s --connect-timeout 1 -m 2 -o /dev/null -w '%{http_code}' "$URL/healthz" 2>/dev/null)
    [ "$hcode" = "200" ] && hub_up=1
fi

lamp_was=$(cat "$LED" 2>/dev/null)
case "$lamp_was" in ''|*[!0-9]*) lamp_was=0 ;; esac
lamp_back() { echo "$lamp_was" >"$LED" 2>/dev/null; }
trap 'lamp_back' EXIT INT TERM HUP

rm -f "$WORK/frames" "$WORK/frame" "$WORK/reply" "$WORK"/f*.jpg "$WORK/text.txt"
: >"$WORK/text.txt"

if [ "$hub_up" = "1" ]; then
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

    code=$(curl -4 -s --connect-timeout 3 -m 15 \
      -o "$WORK/reply" -w '%{http_code}' \
      -H "Authorization: Bearer $TOKEN" \
      -H 'Content-Type: application/octet-stream' \
      -H 'Expect:' \
      --data-binary @"$WORK/frame" \
      "$URL/api/pen/read-photo" 2>/dev/null)
    rm -f "$WORK/frame"
    if [ "$code" = "200" ] && [ -s "$WORK/reply" ]; then
        sqlite3 :memory: "select case when json_extract(cast(readfile('$WORK/reply') as text), '\$.ok') = 1 then coalesce(json_extract(cast(readfile('$WORK/reply') as text), '\$.text'), '') else '' end" >"$WORK/text.txt" 2>/dev/null
        txt=$(cat "$WORK/text.txt")
        if [ -n "$txt" ]; then
            printf '%s' "$txt" >"$LAST_TEXT"
            speak_async "$txt"
        else
            speak_async "没有拍清楚，请再拍一次"
        fi
        cat "$WORK/reply"
        printf '\n'
        rm -f "$WORK/reply"
        exit 0
    fi
    rm -f "$WORK/reply"
fi

# Standalone roaming fallback: capture directly to JPEG and call GLM Vision.
if [ -n "$GLM_API_KEY" ]; then
    echo "$LAMP" >"$LED" 2>/dev/null
    gst-launch-1.0 -q v4l2src device="$DEVICE" num-buffers=6 \
      ! "video/x-raw,format=NV12,width=640,height=480" \
      ! jpegenc quality=82 \
      ! multifilesink location="$WORK/f%02d.jpg" >/dev/null 2>&1
    lamp_back

    jpg=$(ls -1 "$WORK"/f*.jpg 2>/dev/null | tail -1)
    if [ -z "$jpg" ] || [ ! -s "$jpg" ]; then
        printf '{"ok":false,"text":"","error":"camera_failed"}\n'
        exit 0
    fi
    if read_with_glm_image "$jpg" "image/jpeg"; then
        rm -f "$WORK"/f*.jpg
        txt=$(cat "$WORK/text.txt")
        if [ "${#txt}" -ge 2 ] && [ "$txt" != "空" ]; then
            printf '%s' "$txt" >"$LAST_TEXT"
            speak_async "$txt"
            emit_json 1 "$WORK/text.txt" "" "glm"
        else
            : >"$WORK/text.txt"
            speak_async "没有拍清楚，请再拍一次"
            emit_json 0 "$WORK/text.txt" "empty" "glm"
        fi
        exit 0
    fi
    rm -f "$WORK"/f*.jpg
fi

speak_async "没有连上家里服务器"
printf '{"ok":false,"text":"","error":"offline"}\n'
