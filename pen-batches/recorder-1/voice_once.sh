#!/bin/sh
# voice_once.sh <voice-start|voice-ask|voice-memo> [wav] — the pen's microphone for
# the unified pages, the way a push-to-talk turn goes.
#
#   voice-start   starts `arecord` (16 kHz mono, 12 s at most) into
#                 /tmp/vibewand-pen-cmd/voice.wav and returns at once.
#   voice-ask     stops the recording and asks with it. At home the WAV goes to
#                 the hub's POST /api/pen/voice-ask (SenseVoice, then Hermes or
#                 the GLM fallback, with web search when the hub has a WSA key).
#                 Away from home the WAV is heard by the Ark Agent Plan's
#                 recogniser (arkasr.so) and the words go to ask_once.sh, which
#                 answers and speaks. A connection that stalls is tried once
#                 more on a new one.
#   voice-memo    stops the recording and files it as a memo on the hub
#                 (POST /api/pen/voice-memo); away from home there is nowhere to
#                 file it.
# The answer or the confirmation is shown by the page and spoken on the pen.
set -u

VW_DIR=/userdata/vibewand
UNIFIED="$(cd "$(dirname "$0")" && pwd)"
WORK=/tmp/vibewand-pen-cmd
CLOUD_ENV="${PEN_HUB_CLOUD_ENV:-$VW_DIR/cloud.env}"
WAV="$WORK/voice.wav"
REC_PID="$WORK/arecord.pid"

ARK_PLAN_API_KEY=""
if [ -r "$CLOUD_ENV" ]; then
    . "$CLOUD_ENV"
fi

cfg() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "$VW_DIR/config.json" 2>/dev/null | head -1; }
URL=$(cfg api_url)
TOKEN=$(cfg api_token)

speak_async() {
    [ -x "$UNIFIED/speak_once.sh" ] || return 0
    sh "$UNIFIED/stop_speech.sh"
    "$UNIFIED/speak_once.sh" "$1" >/dev/null 2>&1 </dev/null &
}

# ark_hear <wav>: what the plan heard in the WAV, on stdout; returns the ear's
# exit code: 0 heard, 4 nothing, 6 the plan refused, 2 or 5 the link.
ark_hear() {
    attempt=0
    while :; do
        attempt=$((attempt + 1))
        ear=0
        heard=$(ARK_ASR_WAV="$1" ARK_PLAN_API_KEY="$ARK_PLAN_API_KEY" LD_PRELOAD="$UNIFIED/arkasr.so" /bin/true 2>"$WORK/asr.err") || ear=$?
        case "$ear" in
            2|5) [ "$attempt" -lt 2 ] && continue ;;
        esac
        break
    done
    printf '%s' "$heard"
    return "$ear"
}

json_field() { # json_field <file> <path>; empty when the file is missing or not JSON
    [ -s "$1" ] || return 0
    esc=$(sed "s/'/''/g" "$1")
    sqlite3 :memory: "select coalesce(json_extract('$esc', '$2'), '')" 2>/dev/null
}

kind="${1:-voice-ask}"

case "$kind" in
    voice-start)
        if [ -f "$REC_PID" ]; then     # only this page's own arecord: the recorder has one too
            kill "$(cat "$REC_PID" 2>/dev/null)" 2>/dev/null
            rm -f "$REC_PID"
        fi
        sh "$UNIFIED/stop_speech.sh"
        rm -f "$WAV"
        arecord -q -D default -f S16_LE -r 16000 -c 1 -d 12 "$WAV" >/dev/null 2>&1 </dev/null &
        echo $! >"$REC_PID"
        printf '{"ok":true}\n'
        exit 0
        ;;
esac

# Stop the recording and keep the WAV only if something was said.
if [ -f "$REC_PID" ]; then
    kill "$(cat "$REC_PID" 2>/dev/null)" 2>/dev/null
    rm -f "$REC_PID"
fi
sleep 0.3
if [ ! -s "$WAV" ] || [ "$(wc -c <"$WAV" | tr -d ' ')" -lt 5200 ]; then
    rm -f "$WAV"
    speak_async "没有听清，请再说一遍"
    printf '{"ok":false,"text":"","error":"no_speech"}\n'
    exit 0
fi

case "$kind" in
    voice-ask) route="api/pen/voice-ask" ;;
    voice-memo) route="api/pen/voice-memo" ;;
    *) rm -f "$WAV"; printf '{"ok":false,"text":"","error":"bad_kind"}\n'; exit 0 ;;
esac

# 1. The home hub, when it answers.
if [ -n "$URL" ] && [ -n "$TOKEN" ] && [ "$(curl -4 -s --connect-timeout 1 -m 2 -o /dev/null -w '%{http_code}' "$URL/healthz" 2>/dev/null)" = "200" ]; then
    rm -f "$WORK/reply.json"
    code=$(curl -4 -s --connect-timeout 3 -m 35 \
      -o "$WORK/reply.json" -w '%{http_code}' \
      -H "Authorization: Bearer $TOKEN" \
      -H 'Content-Type: application/wav' \
      -H 'Expect:' \
      --data-binary @"$WAV" \
      "$URL/$route" 2>/dev/null)
    rm -f "$WAV"
    if [ "$code" = "200" ] && [ -s "$WORK/reply.json" ]; then
        text=$(json_field "$WORK/reply.json" '$.text')
        ok=$(json_field "$WORK/reply.json" '$.ok')
        err=$(json_field "$WORK/reply.json" '$.error')
        cat "$WORK/reply.json"
        printf '\n'
        rm -f "$WORK/reply.json"
        if [ "$ok" = "1" ] && [ -n "$text" ]; then
            if [ "$kind" = "voice-memo" ]; then
                speak_async "记下了：$text"
            else
                speak_async "$text"
            fi
        else
            case "$err" in
                no_speech) speak_async "没有听清，请再说一遍" ;;
                brain_down) speak_async "家里的大脑没有回应，请稍后再说" ;;
                *) speak_async "没有听清，请再说一遍" ;;
            esac
        fi
        exit 0
    fi
    rm -f "$WORK/reply.json" "$WAV"
    speak_async "没有连上家里服务器"
    printf '{"ok":false,"text":"","error":"offline"}\n'
    exit 0
fi

# 2. Away from home: a memo cannot be filed without the hub; a question needs an ear.
if [ "$kind" = "voice-memo" ]; then
    rm -f "$WAV"
    speak_async "速记要连上家里服务器才能保存"
    printf '{"ok":false,"text":"","error":"offline"}\n'
    exit 0
fi

if [ -z "$ARK_PLAN_API_KEY" ] || [ ! -r "$UNIFIED/arkasr.so" ]; then
    rm -f "$WAV"
    speak_async "出门在外还没有语音识别，请先用下面的问题按钮"
    printf '{"ok":false,"text":"","error":"asr_unavailable"}\n'
    exit 0
fi

ark_hear "$WAV" >"$WORK/asr.txt"
ear=$?
question=$(cat "$WORK/asr.txt" 2>/dev/null)
rm -f "$WAV" "$WORK/asr.err" "$WORK/asr.txt"
if [ "$ear" = 0 ] && [ -n "$question" ]; then
    ASK_SPEAK=1 exec "$UNIFIED/ask_once.sh" "$question"
fi
case "$ear" in
    2|5) speak_async "现在没有网络，连不上大脑"; err=offline ;;
    4) speak_async "没有听清，请再说一遍"; err=no_speech ;;
    *) speak_async "语音识别暂时用不了，请点下面的问题"; err=asr_unavailable ;;
esac
printf '{"ok":false,"text":"","error":"%s"}\n' "$err"
exit 0
