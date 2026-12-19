#!/bin/sh
# sums_once.sh <verb> — 听算口算 for MentalSumsPage.qml (docs/research/plays/games.md 9):
# the sums are made here, on the pen, and what the child says is heard the way AI 聊天
# hears a question (voice_once.sh). The answer is one line of JSON.
#
#   sums-open    the body {"grade":1|2|3|4} makes a round of ten sums, none twice, and
#                answers {"ok":true,"grade":g,"sums":[{"q":"340+520","a":860},…]}: q is
#                the sum (a+b, a-b, a*b, a/b), a its answer
#   sums-hear    starts `arecord` (16 kHz mono, 12 s at most) and returns at once
#   sums-done    ends the recording and has it heard in the background; returns at once
#                {"ok":true,"n":k}, k this hearing's number in the state file
#   sums-stop    the page was left: the recording and the hearing end
#
# A round of speech takes seconds and the hook serves one request at a time, so a verb
# answers at once and the result goes to the state file $WORK/sums.json, which the page
# reads (GET /state/sums) until its n is the one sums-done named:
#   {"ok":true,"n":k,"phase":"hearing"}
#   {"ok":true,"n":k,"phase":"done","heard":"八百六十","error":""}
#   {"ok":false,"n":k,"phase":"done","heard":"","error":"no_speech"}
# with offline for a hub that does not answer and asr_unavailable when there is no ear:
# no hub that has the route, and no key for the plan's. The page judges the number; the
# helper says nothing.
#
# The grades: 1 表内乘除, 2 两位数乘一位数, 3 几百几十加减, 4 除数是一位数的除法.
set -u

VW_DIR="${VW_DIR:-/userdata/vibewand}"
UNIFIED="${UNIFIED:-$(cd "$(dirname "$0")" && pwd)}"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
CLOUD_ENV="${PEN_HUB_CLOUD_ENV:-$VW_DIR/cloud.env}"
SQLITE3="${SQLITE3:-sqlite3}"
CURL="${CURL:-curl}"
ARECORD="${ARECORD:-arecord}"
PS="${PS:-ps}"
OD="${OD:-od}"
URANDOM="${URANDOM:-/dev/urandom}"
STOP_SPEECH="${STOP_SPEECH:-$UNIFIED/stop_speech.sh}"
RADIO_STOP="${RADIO_STOP:-$UNIFIED/radio_stop.sh}"
HEAR_ONCE="${HEAR_ONCE:-$UNIFIED/hear_once.sh}"

STATE="$WORK/sums.json"
WAV="$WORK/sums.wav"
REC_PID="$WORK/sums.pid"
EAR_PID="$WORK/sums-ear.pid"
POST_PID="$WORK/sums-post.pid"
COUNTER="$WORK/sums.n"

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
    heard="$WORK/sums-heard.$$"
    reply="$WORK/sums-reply.$$"
    code=""
    error=""
    rm -f "$heard" "$reply"
    if home; then
        "$CURL" -4 -s --connect-timeout 3 -m 35 -o "$reply" -w '%{http_code}' \
            -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/wav' -H 'Expect:' \
            --data-binary @"$wav" "$URL/api/pen/transcribe" >"$WORK/sums-code.$$" 2>/dev/null </dev/null &
        echo $! >"$POST_PID"
        wait $!
        code=$(cat "$WORK/sums-code.$$" 2>/dev/null)
        rm -f "$WORK/sums-code.$$"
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

# ---- the sums

# roll <max>: the next random byte, under max. The bytes were read once from
# /dev/urandom into R1, R2, … (a function sees its own positional parameters).
roll() {
    eval "r=\${R$i}"
    i=$((i + 1))
    r=$((r % $1))
}

# between <lo> <hi>: a whole number from lo to hi
between() {
    roll $(( $2 - $1 + 1 ))
    r=$(( r + $1 ))
}

# one_sum <grade>: a sum of that grade in SUM, a space between what it asks and its answer
one_sum() {
    case "$1" in
        1)
            roll 2
            if [ "$r" = 0 ]; then
                between 2 9
                a=$r
                between 2 9
                b=$r
                SUM="$a*$b $((a * b))"
            else
                between 2 9
                b=$r
                between 1 9
                c=$r
                SUM="$((b * c))/$b $c"
            fi
            ;;
        2)
            between 12 59
            a=$r
            between 2 9
            b=$r
            SUM="$a*$b $((a * b))"
            ;;
        3)
            roll 2
            if [ "$r" = 0 ]; then
                between 11 49
                a=$r
                between 11 49
                b=$r
                op=+
            else
                # From 120, so that what is taken off is a few hundreds too.
                between 12 99
                a=$r
                between 11 $((a - 1))
                b=$r
                op=-
            fi
            a=$((a * 10))
            b=$((b * 10))
            if [ "$op" = + ]; then c=$((a + b)); else c=$((a - b)); fi
            SUM="$a$op$b $c"
            ;;
        4)
            between 2 9
            b=$r
            between 11 60
            c=$r
            SUM="$((b * c))/$b $c"
            ;;
    esac
}

kind="${1:-}"
mkdir -p "$WORK" 2>/dev/null

case "$kind" in
    sums-open)
        g=$("$SQLITE3" :memory: "select coalesce(json_extract(cast(readfile('$WORK/sums-open.in') as text), '\$.grade'), '')" 2>/dev/null)
        case "$g" in 1|2|3|4) ;; *) printf '{"ok":false,"error":"bad_grade"}\n'; exit 0 ;; esac
        # Hexadecimal bytes, as dict_once.sh reads /dev/urandom on the pen; a shell's
        # arithmetic reads a 0x number.
        bytes=$("$OD" -An -N200 -tx1 "$URANDOM" 2>/dev/null | tr -s ' \n' ' ')
        have=0
        for b in $bytes; do
            have=$((have + 1))
            eval "R$have=\$((0x$b))"
        done
        [ "$have" -ge 190 ] || { printf '{"ok":false,"error":"no_random"}\n'; exit 0; }
        i=1
        sums=""
        made=" "
        count=0
        tries=0
        while [ "$count" -lt 10 ] && [ "$tries" -lt 30 ]; do
            tries=$((tries + 1))
            one_sum "$g"
            q=${SUM% *}
            case "$made" in *" $q "*) continue ;; esac
            made="$made$q "
            count=$((count + 1))
            sums="$sums{\"q\":\"$q\",\"a\":${SUM#* }},"
        done
        [ "$count" -eq 10 ] || { printf '{"ok":false,"error":"no_random"}\n'; exit 0; }
        printf '{"ok":true,"grade":%s,"sums":[%s]}\n' "$g" "${sums%,}"
        ;;
    sums-hear)
        end_recording
        quiet
        rm -f "$WAV"
        "$ARECORD" -q -D default -f S16_LE -r 16000 -c 1 -d 12 "$WAV" >/dev/null 2>&1 </dev/null &
        echo $! >"$REC_PID"
        printf '{"ok":true}\n'
        ;;
    sums-done)
        end_recording
        # The recording is this hearing's alone: a next one may start at once.
        if [ -s "$WAV" ] && [ "$(wc -c <"$WAV" | tr -d ' ')" -ge 5200 ]; then
            n=$(cat "$COUNTER" 2>/dev/null)
            case "$n" in ''|*[!0-9]*) n=0 ;; esac
            n=$((n + 1))
            echo "$n" >"$COUNTER" 2>/dev/null
            take="$WORK/sums-$n-$$.wav"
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
    sums-stop)
        end_recording
        for f in "$POST_PID" "$EAR_PID"; do
            if [ -f "$f" ]; then
                kill "$(cat "$f" 2>/dev/null)" 2>/dev/null
                rm -f "$f"
            fi
        done
        rm -f "$WAV" "$STATE.tmp" "$WORK"/sums-*.wav
        printf '{"ok":true}\n'
        ;;
    *)
        rm -f "$WAV"
        printf '{"ok":false,"error":"bad_kind"}\n'
        ;;
esac
exit 0
