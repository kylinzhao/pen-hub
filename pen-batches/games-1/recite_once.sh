#!/bin/sh
# recite_once.sh <verb> — the ear of 古诗接句 and 成语接龙 (PoemChainPage.qml,
# IdiomChainPage.qml; docs/research/plays/games.md 9): what the child says is heard the
# way AI 聊天 hears a question (voice_once.sh). The lines and the idioms are the page's,
# from games/poems.json and games/idioms.json; the helper only listens. One line of JSON.
#
#   recite-hear   starts `arecord` (16 kHz mono, 12 s at most) and returns at once
#   recite-done   ends the recording and has it heard in the background; returns at once
#                 {"ok":true,"n":k}, k this hearing's number in the state file
#   recite-stop   the page was left: the recording and the hearing end
#
# A round of speech takes seconds and the hook serves one request at a time, so a verb
# answers at once and the result goes to the state file $WORK/recite.json, which the page
# reads (GET /state/recite) until its n is the one recite-done named:
#   {"ok":true,"n":k,"phase":"hearing"}
#   {"ok":true,"n":k,"phase":"done","heard":"疑是地上霜","error":""}
#   {"ok":false,"n":k,"phase":"done","heard":"","error":"no_speech"}
# with offline for a hub that does not answer and asr_unavailable when there is no ear:
# no hub that has the route, and no key for the plan's. The page judges the line; the
# helper says nothing.
set -u

VW_DIR="${VW_DIR:-/userdata/vibewand}"
UNIFIED="${UNIFIED:-$(cd "$(dirname "$0")" && pwd)}"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
CLOUD_ENV="${PEN_HUB_CLOUD_ENV:-$VW_DIR/cloud.env}"
SQLITE3="${SQLITE3:-sqlite3}"
CURL="${CURL:-curl}"
ARECORD="${ARECORD:-arecord}"
PS="${PS:-ps}"
STOP_SPEECH="${STOP_SPEECH:-$UNIFIED/stop_speech.sh}"
RADIO_STOP="${RADIO_STOP:-$UNIFIED/radio_stop.sh}"
HEAR_ONCE="${HEAR_ONCE:-$UNIFIED/hear_once.sh}"

STATE="$WORK/recite.json"
WAV="$WORK/recite.wav"
REC_PID="$WORK/recite.pid"
EAR_PID="$WORK/recite-ear.pid"
POST_PID="$WORK/recite-post.pid"
COUNTER="$WORK/recite.n"

ARK_PLAN_API_KEY=""
if [ -r "$CLOUD_ENV" ]; then
    . "$CLOUD_ENV"
fi

cfg() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "$VW_DIR/config.json" 2>/dev/null | head -1; }
URL=$(cfg api_url)
URL=${URL%/}
TOKEN=$(cfg api_token)

# write <json>: the state file is written whole, under a temporary name and then moved
write() {
    printf '%s\n' "$1" >"$STATE.tmp" 2>/dev/null && mv -f "$STATE.tmp" "$STATE" 2>/dev/null
}

# begun <n>: the hearing has begun and nothing is heard yet
begun() {
    write "{\"ok\":true,\"n\":$1,\"phase\":\"hearing\"}"
}

# result <n> <file> <error>: what an ear wrote in <file> is the result, or the error
# when the file is empty. One line of text, its line breaks made spaces.
result() {
    text="''"
    if [ -s "$2" ]; then
        text="trim(replace(replace(coalesce(cast(readfile('$2') as text), ''), char(13), ''), char(10), ' '))"
    fi
    "$SQLITE3" :memory: "select json_object('ok', json(case when '$3' = '' then 'true' else 'false' end),
        'n', $1, 'phase', 'done', 'heard', coalesce($text, ''), 'error', '$3')" >"$STATE.tmp" 2>/dev/null \
        && [ -s "$STATE.tmp" ] && mv -f "$STATE.tmp" "$STATE"
    rm -f "$2" "$EAR_PID" "$POST_PID"
}

# home: whether the home hub answers
home() {
    [ -n "$URL" ] && [ -n "$TOKEN" ] \
        && [ "$("$CURL" -4 -s --connect-timeout 1 -m 2 -o /dev/null -w '%{http_code}' "$URL/healthz" 2>/dev/null </dev/null)" = "200" ]
}

# ear <n> <wav>: the WAV is heard, at home by the hub (POST /api/pen/transcribe, which
# answers {"ok":bool,"text":"…"}), away by the plan's recogniser, and the result is
# written to the state file under n. Runs detached, with its pid in EAR_PID.
ear() {
    n="$1"
    wav="$2"
    heard="$WORK/recite-heard.$$"
    reply="$WORK/recite-reply.$$"
    code=""
    error=""
    rm -f "$heard" "$reply"
    if home; then
        "$CURL" -4 -s --connect-timeout 3 -m 35 -o "$reply" -w '%{http_code}' \
            -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/wav' -H 'Expect:' \
            --data-binary @"$wav" "$URL/api/pen/transcribe" >"$WORK/recite-code.$$" 2>/dev/null </dev/null &
        echo $! >"$POST_PID"
        wait $!
        code=$(cat "$WORK/recite-code.$$" 2>/dev/null)
        rm -f "$WORK/recite-code.$$"
        case "$code" in
            200)
                # What was heard, without its line breaks, or nothing when it heard nothing.
                "$SQLITE3" :memory: "select replace(replace(trim(json_extract(cast(readfile('$reply') as text), '\$.text')), char(13), ''), char(10), ' ')
                    where length(trim(coalesce(json_extract(cast(readfile('$reply') as text), '\$.text'), ''))) > 0" >"$heard" 2>/dev/null
                [ -s "$heard" ] || error=no_speech
                ;;
            404) error=asr_unavailable ;;    # a hub from before its voice routes
            *) error=offline ;;
        esac
        rm -f "$reply"
    elif [ -n "$ARK_PLAN_API_KEY" ] && [ -r "$UNIFIED/arkasr.so" ] && [ -f "$HEAR_ONCE" ]; then
        # The key travels to the ear in the environment, never on a command line.
        export ARK_PLAN_API_KEY
        sh "$HEAR_ONCE" "$wav" >"$heard" 2>/dev/null
        code=$?
        unset ARK_PLAN_API_KEY
        case "$code" in
            0) [ -s "$heard" ] || error=no_speech ;;
            2|5) error=offline ;;
            4) error=no_speech ;;
            *) error=asr_unavailable ;;
        esac
    else
        error=asr_unavailable
    fi
    rm -f "$wav"
    result "$n" "$heard" "$error"
}

# sounding: whether the pen is playing a sound (an aplay, or the radio's player)
sounding() {
    "$PS" -ef 2>/dev/null | awk '$8 == "aplay" || $8 == "gst-launch-1.0" { found = 1 } END { exit found ? 0 : 1 }'
}

# quiet: whatever sounds is stopped, the radio's player too; when something was, the
# speaker is given its 0.3 s to let go before the microphone opens (they do not overlap).
quiet() {
    busy=0
    sounding && busy=1
    [ -x "$RADIO_STOP" ] && "$RADIO_STOP" >/dev/null 2>&1
    sh "$STOP_SPEECH" >/dev/null 2>&1
    [ "$busy" = 0 ] || sleep 0.3
}

# end_recording: the recorder is stopped, and waited for until it has let the microphone
# go (about 140 ms), so that the next hearing finds the device free.
end_recording() {
    if [ -f "$REC_PID" ]; then
        pid=$(cat "$REC_PID" 2>/dev/null)
        rm -f "$REC_PID"
        kill "$pid" 2>/dev/null
        waited=0
        while kill -0 "$pid" 2>/dev/null && [ "$waited" -lt 25 ]; do
            sleep 0.02
            waited=$((waited + 1))
        done
    fi
}

kind="${1:-}"
mkdir -p "$WORK" 2>/dev/null

case "$kind" in
    recite-hear)
        end_recording
        quiet
        rm -f "$WAV"
        "$ARECORD" -q -D default -f S16_LE -r 16000 -c 1 -d 12 "$WAV" >/dev/null 2>&1 </dev/null &
        echo $! >"$REC_PID"
        printf '{"ok":true}\n'
        ;;
    recite-done)
        end_recording
        # The recording is this hearing's alone: a next one may start at once.
        if [ -s "$WAV" ] && [ "$(wc -c <"$WAV" | tr -d ' ')" -ge 5200 ]; then
            n=$(cat "$COUNTER" 2>/dev/null)
            case "$n" in ''|*[!0-9]*) n=0 ;; esac
            n=$((n + 1))
            echo "$n" >"$COUNTER" 2>/dev/null
            take="$WORK/recite-$n-$$.wav"
            if mv -f "$WAV" "$take" 2>/dev/null && [ -s "$take" ]; then
                begun "$n"
                ( trap '' HUP; ear "$n" "$take" ) >/dev/null 2>&1 </dev/null &
                echo $! >"$EAR_PID"
                printf '{"ok":true,"n":%s}\n' "$n"
                exit 0
            fi
        fi
        rm -f "$WAV"
        printf '{"ok":false,"n":0,"error":"no_speech"}\n'
        ;;
    recite-stop)
        end_recording
        for f in "$POST_PID" "$EAR_PID"; do
            if [ -f "$f" ]; then
                kill "$(cat "$f" 2>/dev/null)" 2>/dev/null
                rm -f "$f"
            fi
        done
        rm -f "$WAV" "$STATE.tmp" "$WORK"/recite-*.wav
        printf '{"ok":true}\n'
        ;;
    *)
        rm -f "$WAV"
        printf '{"ok":false,"error":"bad_kind"}\n'
        ;;
esac
exit 0
