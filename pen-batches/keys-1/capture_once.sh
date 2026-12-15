#!/bin/sh
# capture_once.sh [capture|replay|stop|read-file <imgpath>] — on-pen 识图朗读 helper.
#
#   Takes one shot with the lamp on and the exposure at rest, keeps it as
#   $WORK/last.jpg for the page to show, and reads it: at home through
#   pen-hub's POST /api/pen/read-photo (macOS Vision on 203), away from home
#   through GLM Vision (glm-4.6v on open.bigmodel.cn, the key in cloud.env).
#   Speaks through speak_once.sh (the plan's voice when it answers, else the
#   pen's own) and prints one line of JSON for CapturePage.qml:
#   {"ok":true,"text":...,"source":"hub"|"glm"}, or {"ok":false,"error":...}:
#     camera_failed  no frame came from the camera
#     too_dark       the lamp lights nothing: the lens is covered
#     empty          the frame holds no text the reader can make out
#     hub_down       the home hub answered badly and nothing else could read
#     offline        no network, so no reader could be reached
#
#   The exposure: the sensor's first frames after a stream starts are dark and
#   climb for about eleven frames (measured on the pen, 2026-12-15: mean luma
#   4, 4, 4, 4, 17, 34, 46, 37, 44, 49, 55, 65, then 63 and steady; the sixth
#   frame, the one this helper used to keep, was 17), so the shot is the last
#   of FRAMES frames. GLM, shown a frame without text, answers 200 with an
#   empty string: that is "empty", not a failure of the line. GLM is told not
#   to think first, so that a short answer is never cut by max_tokens.
#
#   Time: the shot takes a second; the hub's reading may take 12 s, and GLM's
#   10 s and, on a second connection, 15 s, so the page's 40 s always outlast
#   this helper.
set -u

VW_DIR=/userdata/vibewand
UNIFIED="$(cd "$(dirname "$0")" && pwd)"
WORK=/tmp/vibewand-capture-once
DEVICE=/dev/video1
LED=/sys/class/leds/camera-led/brightness
LAMP=210
FRAMES=21
FRAME_BYTES=460800
BAND_OFFSET=142080       # row 222 of the Y plane: the strip the camera shows sharply
BAND_BYTES=22400         # 35 rows of 640
DARK=12                  # below this mean luma in the strip the lamp lights nothing
SHOT="$WORK/last.jpg"
LAST_TEXT="$WORK/last.txt"
CLOUD_ENV="${PEN_HUB_CLOUD_ENV:-$VW_DIR/cloud.env}"
GLM_URL="https://open.bigmodel.cn/api/paas/v4/chat/completions"
GLM_PROMPT='这是一支笔的摄像头拍到的一小条画面，通常只有横在画面中间的一条里的字是清楚的。只输出画面里看得清的印刷文字，按原样、从左到右写出来，不要解释，不要翻译。画面里没有看得清的字时，只回复两个字：没有'

mkdir -p "$WORK" 2>/dev/null

# Optional cloud credentials (mode 600 on pen, never in git).
GLM_API_KEY=""
GLM_VISION_MODEL="glm-4.6v"
if [ -r "$CLOUD_ENV" ]; then
    . "$CLOUD_ENV"
fi

speak_async() {
    txt="$1"
    [ -n "$txt" ] || return 0
    [ -x "$UNIFIED/speak_once.sh" ] || return 0
    sh "$UNIFIED/stop_speech.sh"
    "$UNIFIED/speak_once.sh" "$txt" >/dev/null 2>&1 </dev/null &
}

emit_json() {
    ok_flag="$1"
    txt_file="$2"
    err_str="$3"
    src_str="$4"
    sqlite3 :memory: "select json_object('ok', case when $ok_flag = 1 then json('true') else json('false') end, 'text', trim(coalesce(cast(readfile('$txt_file') as text), ''), ' ' || char(10) || char(13)), 'error', '$err_str', 'source', '$src_str')"
}

# nothing_read <text>: the reader's whole answer says that there was no text.
nothing_read() {
    case "$1" in
        ''|空|没有|无) return 0 ;;
    esac
    return 1
}

cmd="${1:-capture}"
case "$cmd" in
    stop)
        sh "$UNIFIED/stop_speech.sh"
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

# read_with_glm_image <image> <mime>: what GLM reads in the image, in
# $WORK/text.txt; returns 1 when GLM could not be asked. A link that stalls is
# tried once more on a new connection.
read_with_glm_image() {
    img_path="$1"
    mime="$2"
    [ -n "$GLM_API_KEY" ] || return 1
    [ -s "$img_path" ] || return 1
    base64 -w 0 "$img_path" >"$WORK/img.b64" 2>/dev/null || return 1
    sqlite3 :memory: >"$WORK/glm_req.json" "select json_object(
        'model', '$GLM_VISION_MODEL',
        'max_tokens', 300,
        'thinking', json('{\"type\":\"disabled\"}'),
        'messages', json_array(
            json_object(
                'role', 'user',
                'content', json_array(
                    json_object('type', 'image_url', 'image_url', json_object('url', 'data:$mime;base64,' || cast(readfile('$WORK/img.b64') as text))),
                    json_object('type', 'text', 'text', '$GLM_PROMPT')
                )
            )
        )
    )" || return 1
    rm -f "$WORK/img.b64" "$WORK/glm_resp.json"
    attempt=0
    code=000
    while [ "$attempt" -lt 2 ]; do
        attempt=$((attempt + 1))
        code=$(curl -4 -s --connect-timeout 6 -m $([ "$attempt" = 1 ] && echo 10 || echo 15) \
          -o "$WORK/glm_resp.json" -w '%{http_code}' \
          -H "Authorization: Bearer $GLM_API_KEY" \
          -H 'Content-Type: application/json' \
          -H 'Expect:' \
          --data-binary @"$WORK/glm_req.json" \
          "$GLM_URL" 2>/dev/null)
        [ "$code" = "200" ] && [ -s "$WORK/glm_resp.json" ] && break
        case "$code" in
            429|401|403) break ;;
        esac
    done
    rm -f "$WORK/glm_req.json"
    [ "$code" = "200" ] && [ -s "$WORK/glm_resp.json" ] || { rm -f "$WORK/glm_resp.json"; return 1; }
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
        if nothing_read "$txt"; then
            : >"$WORK/text.txt"
            speak_async "没看到字，把笔尖贴住字再拍一次"
            emit_json 0 "$WORK/text.txt" "empty" "glm"
        else
            printf '%s' "$txt" >"$LAST_TEXT"
            speak_async "$txt"
            emit_json 1 "$WORK/text.txt" "" "glm"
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

# take_shot: one pass of the camera, FRAMES frames; the last stays as NV12 in
# $WORK/frame and as the JPEG $SHOT. Both come from the same frame.
take_shot() {
    rm -f "$WORK/frames" "$WORK/frame" "$SHOT" "$WORK"/f*.jpg
    gst-launch-1.0 -q v4l2src device="$DEVICE" num-buffers="$FRAMES" \
      ! "video/x-raw,format=NV12,width=640,height=480" ! tee name=t \
      t. ! queue ! filesink location="$WORK/frames" \
      t. ! queue ! jpegenc quality=82 ! multifilesink location="$WORK/f%02d.jpg" >/dev/null 2>&1
    jpg=$(ls -1 "$WORK"/f*.jpg 2>/dev/null | tail -1)
    if [ -n "$jpg" ] && [ -s "$jpg" ]; then
        mv -f "$jpg" "$SHOT"
    fi
    rm -f "$WORK"/f*.jpg
    size=$(wc -c <"$WORK/frames" 2>/dev/null | tr -d ' ')
    case "$size" in ''|*[!0-9]*) size=0 ;; esac
    if [ "$size" -ge "$FRAME_BYTES" ]; then
        tail -c "$FRAME_BYTES" "$WORK/frames" >"$WORK/frame"
    fi
    rm -f "$WORK/frames"
    [ -s "$WORK/frame" ] && [ -s "$SHOT" ]
}

# band_luma: the mean luma of the strip in $WORK/frame, as a whole number.
band_luma() {
    { tail -c +"$((BAND_OFFSET + 1))" "$WORK/frame" 2>/dev/null | head -c "$BAND_BYTES" 2>/dev/null; } \
      | od -An -v -tu1 | awk '{ for (k = 1; k <= NF; k++) s += $k; n += NF } END { if (n > 0) printf "%d", s / n; else print 0 }'
}

lamp_was=$(cat "$LED" 2>/dev/null)
case "$lamp_was" in ''|*[!0-9]*) lamp_was=0 ;; esac
lamp_back() { echo "$lamp_was" >"$LED" 2>/dev/null; }
trap 'lamp_back' EXIT INT TERM HUP

rm -f "$WORK/reply" "$WORK/text.txt"
: >"$WORK/text.txt"

echo "$LAMP" >"$LED" 2>/dev/null
shot_ok=0
take_shot && shot_ok=1
lamp_back

if [ "$shot_ok" != "1" ]; then
    rm -f "$WORK/frame"
    speak_async "没有拍到画面，请再拍一次"
    printf '{"ok":false,"text":"","error":"camera_failed"}\n'
    exit 0
fi

if [ "$(band_luma)" -lt "$DARK" ]; then
    rm -f "$WORK/frame"
    speak_async "太暗了，看看镜头有没有被挡住"
    printf '{"ok":false,"text":"","error":"too_dark"}\n'
    exit 0
fi

# 1. The home hub, when it answers.
if [ "$hub_up" = "1" ]; then
    code=$(curl -4 -s --connect-timeout 3 -m 12 \
      -o "$WORK/reply" -w '%{http_code}' \
      -H "Authorization: Bearer $TOKEN" \
      -H 'Content-Type: application/octet-stream' \
      -H 'Expect:' \
      --data-binary @"$WORK/frame" \
      "$URL/api/pen/read-photo" 2>/dev/null)
    if [ "$code" = "200" ] && [ -s "$WORK/reply" ]; then
        sqlite3 :memory: "select case when json_extract(cast(readfile('$WORK/reply') as text), '\$.ok') = 1 then coalesce(json_extract(cast(readfile('$WORK/reply') as text), '\$.text'), '') else '' end" >"$WORK/text.txt" 2>/dev/null
        txt=$(cat "$WORK/text.txt")
        if nothing_read "$txt"; then
            : >"$WORK/text.txt"
            speak_async "没看到字，把笔尖贴住字再拍一次"
        else
            printf '%s' "$txt" >"$LAST_TEXT"
            speak_async "$txt"
        fi
        cat "$WORK/reply"
        printf '\n'
        rm -f "$WORK/reply" "$WORK/frame"
        exit 0
    fi
    rm -f "$WORK/reply"
fi
rm -f "$WORK/frame"

# 2. Away from home: GLM Vision reads the shot.
if [ -n "$GLM_API_KEY" ]; then
    if read_with_glm_image "$SHOT" "image/jpeg"; then
        txt=$(cat "$WORK/text.txt")
        if nothing_read "$txt"; then
            : >"$WORK/text.txt"
            speak_async "没看到字，把笔尖贴住字再拍一次"
            emit_json 0 "$WORK/text.txt" "empty" "glm"
        else
            printf '%s' "$txt" >"$LAST_TEXT"
            speak_async "$txt"
            emit_json 1 "$WORK/text.txt" "" "glm"
        fi
        exit 0
    fi
fi

if [ "$hub_up" = "1" ]; then
    speak_async "家里服务器没有回应，请稍后再拍"
    printf '{"ok":false,"text":"","error":"hub_down"}\n'
else
    speak_async "现在没有网络，连不上大脑"
    printf '{"ok":false,"text":"","error":"offline"}\n'
fi
exit 0
