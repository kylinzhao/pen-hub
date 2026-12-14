#!/bin/sh
# tuner_once.sh <tuner-start|tuner-stop|tuner-tone|tuner-tone-stop> — 吉他调音大师:
# the pen's microphone as a pitch meter, and the reference tones of its strings.
#
#   tuner-start       {"mode":"guitar","tuning":"std","a4":440}
#                     Ends whatever the tuner ran, leaves the meter behind and
#                     answers {"ok":true,"mode","tuning"} once the meter has
#                     written its first frame ({"ok":false,"error":
#                     "meter_failed"} when it could not start):
#                         arecord | pentools pitch ... o=$WORK/tuner.json &
#   tuner-stop        Ends the meter and any tone, and removes the state.
#                     {"ok":true}
#   tuner-tone        {"note":"A2","dur":2,"a4":440}          one reference tone
#                     {"all":"std","mode":"guitar","a4":440}  every string, 6 to 1
#                     {"notes":"60,64,67","dur":1.5,"a4":440} a chord, strummed
#                     Ends the meter first: the pen hears and speaks one at a
#                     time. Answers at once; the round reports through the state.
#   tuner-tone-stop   Ends the tone and answers when the state says so. {"ok":true}
#
# The body is $WORK/<verb>.in: a JSON object when there is one (anything else
# answers {"ok":false,"error":"bad_body"}), removed once read, so a request
# without a body does not reuse the last one's. Every field is checked against
# a whitelist before any of it reaches a command line; one that fails answers
# {"ok":false,"error":"bad_<field>"} and nothing is started or stopped.
#
# The state file is $WORK/tuner.json, which the page reads through GET
# /state/tuner. While the meter runs, pentools rewrites it with its frames:
#   {"seq","t","on","f","fraw","midi","n","note","cents","clar","rms","pk"}
# While a tone sounds, the round that plays it writes, for each note:
#   {"tone":1,"midi":45,"note":"A2","on":0}    ("note" when the body named one)
# and when the round has ended, or was stopped:
#   {"tone":0,"on":0}
#
# mode is guitar, ukulele, violin or chromatic; tuning is one of the eight
# guitar tunings (std ebd drd dad opd opg ope drc), or std for the others; a4
# is 415 to 446 Hz; dur is 0.3 to 6 seconds, how long a reference tone stays
# audible (2 for one note, 1.2 for a round of strings, 1.5 for a chord).
#
# One writer at a time owns the state: the verb that runs, or the round it
# left behind. A verb takes it back by ending the round behind $WORK/tuner.pid
# and waiting until that is gone, so nothing writes late. The rounds are named
# in docs/research/plays/contract.md 3: a pipeline started by the helper and
# left behind, its programs ended by name (killall -q) and its shell by pid.
set -u

UNIFIED="$(cd "$(dirname "$0")" && pwd)"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
PENT="${PENT:-/userdata/vibewand/unified/pentools}"
ARECORD="${ARECORD:-arecord}"
APLAY="${APLAY:-aplay}"
STATE="$WORK/tuner.json"
PIDFILE="$WORK/tuner.pid"
LOG="$WORK/tuner.log"
IN=""  # the request body, $WORK/<verb>.in

mkdir -p "$WORK" 2>/dev/null

die() { # die <error>: the answer of a refused request; its body goes with it
    [ -n "$IN" ] && rm -f "$IN"
    printf '{"ok":false,"error":"%s"}\n' "$1"
    exit 0
}

# The rate every helper plays and records at (audio.cfg); 16000 when it cannot be read.
RATE=$(sed -n 's/^rate=//p' "$UNIFIED/audio.cfg" 2>/dev/null | head -1)
case "$RATE" in
    [0-9][0-9][0-9][0-9]|[0-9][0-9][0-9][0-9][0-9]) ;;
    *) RATE=16000 ;;
esac

jfield() { # jfield <path>: a field of the body as text; empty when the body is not JSON or has no such field
    [ -s "$IN" ] || return 0
    sqlite3 :memory: "select coalesce(json_extract(cast(readfile('$IN') as text), '$1'), '')" 2>/dev/null
}

read_body() { # read_body: the body is a JSON object, or there is none; anything else is refused
    [ -s "$IN" ] || return 0
    shape=$(sqlite3 :memory: "select case json_type(cast(readfile('$IN') as text)) when 'object' then 1 else 0 end" 2>/dev/null)
    [ "$shape" = 1 ] || die bad_body
}

# hundredths: the number $1 counted in hundredths, or -1 when it is not written
# as 0 to 999 with at most two decimals and no leading zero.
hundredths() {
    case "$1" in
        [1-9]|[1-9][0-9]|[1-9][0-9][0-9])
            hundredths=$(( $1 * 100 )) ;;
        [0-9].[0-9]|[1-9][0-9].[0-9]|[1-9][0-9][0-9].[0-9])
            hundredths=$(( ${1%.*} * 100 + ${1#*.}0 )) ;;
        [0-9].[0-9][0-9]|[1-9][0-9].[0-9][0-9]|[1-9][0-9][0-9].[0-9][0-9])
            hundredths=$(( ${1%.*} * 100 + ${1#*.} )) ;;
        *)
            hundredths=-1 ;;
    esac
}

# note_midi <note>: midi, the MIDI number of a note written like A2, D#2 or Bb3 (A4 is 69).
note_midi() {
    case "$1" in
        C*) pc=0 ;;
        D*) pc=2 ;;
        E*) pc=4 ;;
        F*) pc=5 ;;
        G*) pc=7 ;;
        A*) pc=9 ;;
        B*) pc=11 ;;
    esac
    case "$1" in
        *'#'*) pc=$((pc + 1)) ;;
        *b*) pc=$((pc - 1)) ;;
    esac
    midi=$(( 12 * ( ${1##*[!0-9]} + 1 ) + pc ))
}

read_a4() { # a4 from the body, 440 when it has none
    a4=$(jfield '$.a4')
    [ -n "$a4" ] || a4=440
    hundredths "$a4"
    [ "$hundredths" -ge 41500 ] && [ "$hundredths" -le 44600 ] || die bad_a4
}

check_mode() { # mode is one of the four, and the table knows mode and tuning together
    case "$mode" in
        guitar|ukulele|violin|chromatic) ;;
        *) die bad_mode ;;
    esac
    table || die bad_tuning
}

# read_mode: mode, tuning and a4 from the body (guitar, std and 440 when it has
# none), and the table of that tuning.
read_mode() {
    mode=$(jfield '$.mode')
    tuning=$(jfield '$.tuning')
    read_a4
    [ -n "$mode" ] || mode=guitar
    [ -n "$tuning" ] || tuning=std
    check_mode
}

# table: strings, the MIDI numbers of the tuning's strings from 6 to 1 (none
# in chromatic mode), and what the meter hears: the lowest and the highest
# pitch it looks for, its two thresholds and its two filters
# (docs/research/plays/tuner.md 3.6).
table() {
    case "$mode:$tuning" in
        guitar:std) strings="40 45 50 55 59 64"; ear="55 700 0.15 0.004 800 40" ;;
        guitar:ebd) strings="39 44 49 54 58 63"; ear="55 700 0.15 0.004 800 40" ;;
        guitar:drd) strings="38 45 50 55 59 64"; ear="55 700 0.15 0.004 800 40" ;;
        guitar:dad) strings="38 45 50 55 57 62"; ear="55 700 0.15 0.004 800 40" ;;
        guitar:opd) strings="38 45 50 54 57 62"; ear="55 700 0.15 0.004 800 40" ;;
        guitar:opg) strings="38 43 50 55 59 62"; ear="55 700 0.15 0.004 800 40" ;;
        guitar:ope) strings="40 47 52 56 59 64"; ear="55 700 0.15 0.004 800 40" ;;
        guitar:drc) strings="36 43 48 53 57 62"; ear="50 700 0.15 0.004 700 40" ;;
        ukulele:std) strings="67 60 64 69"; ear="170 600 0.12 0.004 1000 40" ;;
        violin:std) strings="55 62 69 76"; ear="180 800 0.12 0.004 1200 60" ;;
        chromatic:std) strings=""; ear="55 1100 0.15 0.004 0 40" ;;
        *) return 1 ;;
    esac
    set -- $ear
    p_min=$1
    p_max=$2
    p_thr=$3
    p_rms=$4
    p_lp=$5
    p_hp=$6
}

write_state() { # write_state <json>: the state file, whole
    printf '%s\n' "$1" >"$STATE.tmp"
    mv -f "$STATE.tmp" "$STATE"
}

# stop_round: ends the round behind the pid file, the consumers of the sound
# first and then its producers, and waits until it is gone. ran is 1 when there
# was one; was_tone is 1 when it was a tone.
stop_round() {
    ran=0
    was_tone=0
    [ -e "$PIDFILE" ] || return 0
    ran=1
    grep -q '"tone":1' "$STATE" 2>/dev/null && was_tone=1
    round_pid=$(cat "$PIDFILE" 2>/dev/null)
    rm -f "$PIDFILE"
    # The programs of the round by name, not the engine: it is fed by arecord or
    # feeds aplay, so it ends with them, and pentools is also the name of what
    # another play left running (the radio's scope).
    killall -q aplay 2>/dev/null
    killall -q arecord 2>/dev/null
    n=0
    while [ -n "$round_pid" ] && kill -0 "$round_pid" 2>/dev/null && [ "$n" -lt 25 ]; do
        sleep 0.02
        n=$((n + 1))
    done
    [ -n "$round_pid" ] && kill "$round_pid" 2>/dev/null
    return 0
}

# The rounds, each run in the background behind the pid file. A round's shell
# outlives its programs, so "the shell is gone" means the programs are too.

meter_round() {
    "$ARECORD" -q -D default -f S16_LE -r "$RATE" -c 1 -t raw 2>>"$LOG" |
        "$PENT" pitch "r=$RATE" "min=$p_min" "max=$p_max" "thr=$p_thr" "rms=$p_rms" \
            "lp=$p_lp" "hp=$p_hp" "a4=$a4" frame=2 "o=$STATE" >>"$LOG" 2>&1
    rm -f "$PIDFILE"
}

step_state() { # step_state <midi=45|notes=60,64,67>: the state line while that step sounds
    case "$1" in
        midi=*) printf '{"tone":1,"midi":%s%s,"on":0}' "${1#midi=}" "$tone_note" ;;
        *) printf '{"tone":1,"on":0}' ;;
    esac
}

# tone_round: the steps of `steps` one after the other. It goes on while its
# pid file is there: a verb ends it by removing that file, never by killing
# only the programs, which would let it start the next note.
tone_round() {
    for step in $steps; do
        [ -e "$PIDFILE" ] || break
        write_state "$(step_state "$step")"
        case "$step" in
            notes=*) "$PENT" synth chord "$step" style=strum $synth 2>>"$LOG" | "$APLAY" $play >>"$LOG" 2>&1 ;;
            *) "$PENT" synth tone "$step" $synth 2>>"$LOG" | "$APLAY" $play >>"$LOG" 2>&1 ;;
        esac
    done
    rm -f "$PIDFILE"
    write_state '{"tone":0,"on":0}'
}

do_start() {
    read_mode
    stop_round
    [ "$was_tone" = 1 ] && sleep 0.3
    rm -f "$STATE" "$LOG"
    : >"$PIDFILE"
    ( meter_round ) >/dev/null 2>&1 </dev/null &
    meter_pid=$!
    printf '%s\n' "$meter_pid" >"$PIDFILE"
    n=0
    while [ ! -s "$STATE" ] && kill -0 "$meter_pid" 2>/dev/null && [ "$n" -lt 50 ]; do
        sleep 0.02
        n=$((n + 1))
    done
    if [ -s "$STATE" ]; then
        printf '{"ok":true,"mode":"%s","tuning":"%s"}\n' "$mode" "$tuning"
        return 0
    fi
    kill "$meter_pid" 2>/dev/null
    killall -q arecord 2>/dev/null
    wait "$meter_pid" 2>/dev/null
    rm -f "$PIDFILE" "$STATE"
    printf '{"ok":false,"error":"meter_failed"}\n'
}

do_stop() {
    stop_round
    rm -f "$STATE" "$LOG"
    printf '{"ok":true}\n'
}

do_tone() {
    note=$(jfield '$.note')
    all=$(jfield '$.all')
    notes=$(jfield '$.notes')
    dur=$(jfield '$.dur')
    play="-q -D default -f S16_LE -r $RATE -c 1 -t raw"
    tone_note=""
    if [ -n "$all" ]; then
        mode=$(jfield '$.mode')
        tuning=$all
        read_a4
        [ -n "$mode" ] || mode=guitar
        check_mode
        [ -z "$note" ] && [ -z "$notes" ] || die bad_all
        default_dur=1.2
        steps=""
        for m in $strings; do
            steps="$steps midi=$m"
        done
        steps=${steps# }
        [ -n "$steps" ] || die bad_all
        answer="\"tone\":\"all\",\"tuning\":\"$tuning\",\"notes\":$(echo "$strings" | wc -w | tr -d ' ')"
    elif [ -n "$note" ]; then
        read_a4
        [ -z "$notes" ] || die bad_note
        case "$note" in
            [A-G][1-6]|[A-G]"#"[1-6]|[A-G]b[1-6]) ;;
            *) die bad_note ;;
        esac
        default_dur=2
        note_midi "$note"
        steps="midi=$midi"
        tone_note=",\"note\":\"$note\""
        answer="\"tone\":\"$note\",\"midi\":$midi"
    elif [ -n "$notes" ]; then
        read_a4
        case "$notes" in
            *[!0-9,]*) die bad_notes ;;
        esac
        count=0
        for m in $(echo "$notes" | tr ',' ' '); do
            case "$m" in
                [1-9][0-9]|[1-9][0-9][0-9]) ;;
                *) die bad_notes ;;
            esac
            [ "$m" -ge 12 ] && [ "$m" -le 108 ] || die bad_notes
            count=$((count + 1))
        done
        [ "$count" -ge 2 ] && [ "$count" -le 6 ] || die bad_notes
        default_dur=1.5
        steps="notes=$notes"
        answer="\"tone\":\"chord\",\"notes\":$count"
    else
        die bad_note
    fi
    [ -n "$dur" ] || dur=$default_dur
    hundredths "$dur"
    [ "$hundredths" -ge 30 ] && [ "$hundredths" -le 600 ] || die bad_dur
    answer="$answer,\"dur\":$dur"
    # A plucked string, as pentools 0.2 makes it, rings for 3.5 s to -60 dB and
    # `ring=` scales that. A note audible for dur seconds is one that reaches
    # -40 dB then: a ring of 1.5 times dur. The note itself sounds until it has
    # rung out, whatever dur= says, which only pads the stream.
    ring=$(( hundredths * 3 / 7 ))
    synth="vol=0.8 timbre=guitar r=$RATE a4=$a4 dur=0.3 ring=$((ring / 100)).$(printf '%02d' $((ring % 100)))"
    stop_round
    [ "$ran" = 1 ] && sleep 0.3
    rm -f "$STATE"
    : >"$PIDFILE"
    write_state "$(step_state "${steps%% *}")"
    ( tone_round ) >/dev/null 2>&1 </dev/null &
    round_pid=$!
    printf '%s\n' "$round_pid" >"$PIDFILE"
    printf '{"ok":true,%s}\n' "$answer"
}

do_tone_stop() {
    stop_round
    write_state '{"tone":0,"on":0}'
    printf '{"ok":true}\n'
}

verb="${1:-}"
case "$verb" in
    tuner-start|tuner-stop|tuner-tone|tuner-tone-stop) ;;
    *) die unknown_verb ;;
esac
IN="$WORK/$verb.in"
read_body
case "$verb" in
    tuner-start) do_start ;;
    tuner-stop) do_stop ;;
    tuner-tone) do_tone ;;
    tuner-tone-stop) do_tone_stop ;;
esac
rm -f "$IN"
