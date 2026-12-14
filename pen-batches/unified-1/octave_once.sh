#!/bin/sh
# octave_once.sh <octave-start|octave-stop|octave-play|octave-db> — the helper of
# the OCTAVE 音乐工具箱, behind pen_cmd.sh. The body of the request is in
# $WORK/<verb>.in, where the hook put it (docs/research/plays/contract.md).
#
#   octave-start   {"tool":"hold"|"range"|"scope"|"tap","a4":440,"gain":0}
#                        the microphone, into $WORK/octave-<tool>.json
#                  {"tool":"metro","bpm":100,"sig":"4/4","sub":1}
#                  {"tool":"drone","root":60,"timbre":"tanpura"}
#                        the speaker, until it is stopped
#                  answers {"ok":true,"t0":<ms>} at once; the sound runs on
#   octave-stop    {"what":"capture"|"play"|"metro"|"drone"|"all"}  {"ok":true}
#   octave-play    {"events":[[start_s,midi,dur_s,vel],...],"wave":"piano","a4":440}
#                  a sequence that ends by itself. $WORK/octave-play.json is
#                  {"done":false,"t0":<ms>} while it plays, done:true after
#   octave-db      {"get":["home_last",...]} → {"ok":true,"values":{...}}, a
#                  missing key being null; {"set":{"home_last":"scale"}} → ok
#                  (sqlite: $OCTAVE_DB)
#
# The microphone and the speaker never work at once on this pen: a verb that
# starts one stops the other first and lets it settle. Every field of a body
# is checked against what it may be before any of it reaches a command line,
# and the events of octave-play go into a file that pentools reads, never
# onto a line.
set -u

UNIFIED="$(cd "$(dirname "$0")" && pwd)"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
PENT="${PENT:-$UNIFIED/pentools}"
ARECORD="${ARECORD:-arecord}"
APLAY="${APLAY:-aplay}"
DB="${OCTAVE_DB:-/userdata/vibewand/octave/octave.db}"
RATE="$(sed -n 's/^rate=//p' "$UNIFIED/audio.cfg" 2>/dev/null | head -1)"

case "$RATE" in ''|*[!0-9]*) RATE=16000 ;; esac
mkdir -p "$WORK" 2>/dev/null

verb="${1:-}"
IN="$WORK/$verb.in"

refuse() { # the caller's mistake, as the page reads it
    printf '{"ok":false,"error":"%s"}\n' "$1"
    exit 0
}

put_state() { # put_state <name> <json>: whole, through a temporary name
    printf '%s\n' "$2" >"$WORK/$1.json.tmp" && mv -f "$WORK/$1.json.tmp" "$WORK/$1.json"
}

now_ms() { # the wall clock the page's Date.now() reads, in milliseconds
    sqlite3 :memory: "select cast((julianday('now') - 2440587.5) * 86400000 as integer)" 2>/dev/null
}

# field <json path>: the body's value there, '' when the body has none
field() {
    [ -s "$IN" ] || return 0
    sqlite3 :memory: "select coalesce(json_extract(cast(readfile('$IN') as text), '$1'), '')" 2>/dev/null
}

# whole <value> <min> <max>: a whole number, a minus in front allowed, in the range
whole() {
    case "$1" in -*) w="${1#-}" ;; *) w="$1" ;; esac
    case "$w" in ''|*[!0-9]*) return 1 ;; esac
    [ "$1" -ge "$2" ] && [ "$1" -le "$3" ]
}

alive() { kill -0 "$1" 2>/dev/null; }

# kill_tag <pid file> <role> [signal]: every live program of that role
kill_tag() {
    [ -r "$1" ] || return 0
    while read -r t p; do
        if [ "$t" = "$2" ] && alive "$p"; then
            kill "${3:-TERM}" "$p" 2>/dev/null
        fi
    done <"$1"
}

# live_tag <pid file> <roles>: 0 while a program of one of these roles is alive
live_tag() {
    live=1
    [ -r "$1" ] || return 1
    while read -r t p; do
        if alive "$p"; then
            case "$2" in
                *"$t"*) live=0 ;;
            esac
        fi
    done <"$1"
    return "$live"
}

# wait_gone <pid file> <roles> <tenths of a second at most>
wait_gone() {
    n=0
    while live_tag "$1" "$2" && [ "$n" -lt "$3" ]; do
        sleep 0.05
        n=$((n + 2))
    done
}

# stop_group <name>: ends the pipeline behind $WORK/<name>.pid and returns once
# it and the shell that holds it are gone. pentools goes first: what it made
# of the microphone ends with it, and the microphone is let go. aplay is given
# time to finish what pentools wrote on its way out (a fade, not a click)
# before it is made to, and the shell that holds the pipeline to write the
# run's last state. 1 when there was no such pipeline.
stop_group() {
    pf="$WORK/$1.pid"
    [ -s "$pf" ] || return 1
    kill_tag "$pf" s
    kill_tag "$pf" p
    wait_gone "$pf" sp 6
    kill_tag "$pf" s KILL
    kill_tag "$pf" p KILL
    wait_gone "$pf" a 10
    kill_tag "$pf" a KILL
    wait_gone "$pf" w 10
    kill_tag "$pf" w KILL
    rm -f "$pf"
    return 0
}

stop_capture() { stop_group octave-capture; }

# The speaker is one thing here: the one-shot sequence, the metronome and the
# drone take turns. 0 when one of them was sounding.
stop_speaker() {
    sounding=1
    for g in play metro drone; do
        stop_group "octave-$g" && sounding=0
    done
    return "$sounding"
}

# reap: what the pid files never saw, by the name of the microphone and the
# player. The engine is left alone: it is fed by arecord or feeds aplay and
# ends with them, and pentools is also the name of what another play left
# running (the radio's scope).
reap() {
    for t in "$APLAY" "$ARECORD"; do
        killall -q "${t##*/}" 2>/dev/null || true
    done
}

# A program of a pipeline notes its own pid with its role (p the microphone,
# s pentools, a aplay) and becomes itself, so the pid stays true. The shell
# that holds the pipeline is w. $$ in a ( ) group is this helper's pid, which
# is why each program starts through its own sh.
# The words after the script are the pid file, the role, a file for its
# standard input (or -), then the program. When the shell that holds a
# pipeline leaves, by itself or made to, it takes the pid file with it, so
# what is over is never taken for running.
# shellcheck disable=SC2016
SPAWN='echo "$1 $$" >>"$0"; i="$2"; shift 2; [ "$i" = - ] || exec "$@" <"$i"; exec "$@"'

# The programs of a group note their pids as they start, a moment later. The
# verb answers once the file holds them all, so a stop that follows at once,
# or a crash of the page that started them, still finds something to end.
wait_pids() { # wait_pids <group> <how many programs>
    n=0
    while [ "$n" -lt 25 ]; do
        lines="$(wc -l <"$WORK/octave-$1.pid" 2>/dev/null)"
        [ "${lines:-0}" -ge "$2" ] && return 0
        sleep 0.02
        n=$((n + 1))
    done
}

start_capture() { # the tool, then what pentools is told; the microphone feeds it
    cap_tool="$1"
    rm -f "$WORK/octave-$1.json" "$WORK/octave-capture.pid"
    shift
    (
        sh -c "$SPAWN" "$WORK/octave-capture.pid" p - "$ARECORD" -q -D default -f S16_LE -r "$RATE" -c 1 -t raw |
            sh -c "$SPAWN" "$WORK/octave-capture.pid" s - "$PENT" "$@"
        rm -f "$WORK/octave-capture.pid"
    ) >"$WORK/octave-capture.log" 2>&1 </dev/null &
    echo "w $!" >>"$WORK/octave-capture.pid"
    wait_pids capture 3
    # The pen's microphone is one device, and a recorder that found it busy is
    # gone in a few hundredths of a second (measured on the pen, 2026-12-15).
    # The verb answers with the first frame, which comes about 200 ms after the
    # start there; a recorder gone before any frame is no_mic.
    cap_n=0
    while [ "$cap_n" -lt 50 ]; do
        [ -s "$WORK/octave-$cap_tool.json" ] && return 0
        live_tag "$WORK/octave-capture.pid" p || break
        sleep 0.02
        cap_n=$((cap_n + 1))
    done
    live_tag "$WORK/octave-capture.pid" p && return 0
    stop_group octave-capture
    refuse no_mic
}

start_speaker() { # the group, a file for pentools' input (or -), pentools and its words
    g="$1"
    in="$2"
    shift 2
    rm -f "$WORK/octave-$g.pid"
    (
        sh -c "$SPAWN" "$WORK/octave-$g.pid" s "$in" "$@" |
            sh -c "$SPAWN" "$WORK/octave-$g.pid" a - "$APLAY" -q -D default -f S16_LE -r "$RATE" -c 1 -t raw
        if [ "$g" = play ]; then
            # After the sound the same state, done. A page compares t0 with
            # the one its request got, so a stopped run never answers for the next.
            put_state octave-play "{\"done\":true,\"t0\":$t0}"
        fi
        rm -f "$WORK/octave-$g.pid"
    ) >"$WORK/octave-$g.log" 2>&1 </dev/null &
    echo "w $!" >>"$WORK/octave-$g.pid"
    wait_pids "$g" 3
}

# The microphone and the speaker do not overlap (RK817): the other one is
# stopped first, and the pen gets 0.3 s when something was really running.
take_turn() { # take_turn capture|speaker
    if [ "$1" = speaker ]; then
        stop_speaker
        if stop_capture; then sleep 0.3; fi
    else
        stop_capture
        if stop_speaker; then sleep 0.3; fi
    fi
}

# The last state of a stopped sequence: done, under the run's own t0, so the
# page waiting for that run is let go. The run writes the same when it ends alone.
play_done() {
    t0="$(sed -n 's/.*"t0":\([0-9]*\).*/\1/p' "$WORK/octave-play.json" 2>/dev/null | head -1)"
    put_state octave-play "{\"done\":true,\"t0\":${t0:-0}}"
}

case "$verb" in
    octave-start)
        tool="$(field '$.tool')"
        a4="$(field '$.a4')"
        [ -n "$a4" ] || a4=440
        whole "$a4" 415 446 || refuse bad_a4
        case "$tool" in
            metro|drone) kind=speaker ;;
            hold|range|scope|tap) kind=capture ;;
            *) refuse bad_tool ;;
        esac
        case "$tool" in
            metro)
                bpm="$(field '$.bpm')"
                sig="$(field '$.sig')"
                sub="$(field '$.sub')"
                [ -n "$bpm" ] || bpm=120
                [ -n "$sig" ] || sig=4/4
                [ -n "$sub" ] || sub=1
                whole "$bpm" 20 300 || refuse bad_bpm
                whole "$sub" 1 4 || refuse bad_sub
                case "$sig" in
                    2/4|3/4|4/4|5/4|6/8|7/8|12/8) ;;
                    *) refuse bad_sig ;;
                esac
                ;;
            drone)
                root="$(field '$.root')"
                timbre="$(field '$.timbre')"
                [ -n "$root" ] || root=48
                [ -n "$timbre" ] || timbre=tanpura
                whole "$root" 28 84 || refuse bad_root
                case "$timbre" in
                    tanpura|organ|string|sine) ;;
                    *) refuse bad_timbre ;;
                esac
                ;;
            scope)
                gain="$(field '$.gain')"
                [ -n "$gain" ] || gain=0
                whole "$gain" -6 30 || refuse bad_gain
                ;;
        esac
        take_turn "$kind"
        t0="$(now_ms)"
        [ -n "$t0" ] || t0=0
        case "$tool" in
            hold) start_capture hold analyz hold "r=$RATE" "a4=$a4" frame=1 "o=$WORK/octave-hold.json" ;;
            range) start_capture range analyz range "r=$RATE" "a4=$a4" frame=1 "o=$WORK/octave-range.json" ;;
            tap) start_capture tap scope "r=$RATE" bands=32 gain=0 "a4=$a4" frame=1 "o=$WORK/octave-tap.json" ;;
            scope) start_capture scope scope "r=$RATE" bands=32 "gain=$gain" "a4=$a4" frame=1 "o=$WORK/octave-scope.json" ;;
            metro)
                printf 'bpm=%s\nsig=%s\nsub=%s\nstop=0\n' "$bpm" "$sig" "$sub" >"$WORK/octave-metro.cfg"
                rm -f "$WORK/octave-metro.json"
                start_speaker metro - "$PENT" synth metro "bpm=$bpm" "sig=$sig" "sub=$sub" vol=0.9 "r=$RATE" "cfg=$WORK/octave-metro.cfg" pace=0.2 max=0 "o=$WORK/octave-metro.json"
                ;;
            drone)
                printf 'stop=0\nmidi=%s\nvol=0.5\n' "$root" >"$WORK/octave-drone.cfg"
                put_state octave-drone "{\"on\":1,\"root\":$root,\"timbre\":\"$timbre\"}"
                start_speaker drone - "$PENT" synth drone "midi=$root" "timbre=$timbre" vol=0.5 "r=$RATE" "cfg=$WORK/octave-drone.cfg" pace=0.2 max=0 "a4=$a4"
                ;;
        esac
        printf '{"ok":true,"t0":%s}\n' "$t0"
        ;;
    octave-stop)
        what="$(field '$.what')"
        [ -n "$what" ] || what=all
        case "$what" in
            capture) stop_capture ;;
            play)
                stop_group octave-play
                play_done
                ;;
            metro) stop_group octave-metro ;;
            drone)
                stop_group octave-drone
                put_state octave-drone '{"on":0}'
                ;;
            all)
                stop_speaker
                stop_capture
                reap
                play_done
                put_state octave-drone '{"on":0}'
                ;;
            *) refuse bad_what ;;
        esac
        printf '{"ok":true}\n'
        ;;
    octave-play)
        [ -s "$IN" ] || refuse bad_body
        wave="$(field '$.wave')"
        case "$wave" in
            piano|pluck|guitar|wood|sine|organ|string) ;;
            *) refuse bad_wave ;;
        esac
        a4="$(field '$.a4')"
        [ -n "$a4" ] || a4=440
        whole "$a4" 415 446 || refuse bad_a4
        body="cast(readfile('$IN') as text)"
        check="$(sqlite3 :memory: "select case
            when json_valid($body) = 0 then 'bad_body'
            when json_type(json_extract($body, '\$.events')) <> 'array' then 'bad_events'
            when json_array_length(json_extract($body, '\$.events')) < 1 then 'bad_events'
            when json_array_length(json_extract($body, '\$.events')) > 512 then 'too_many'
            when exists(select 1 from json_each(json_extract($body, '\$.events')) e
                where json_type(e.value) <> 'array' or json_array_length(e.value) <> 4
                   or json_type(e.value, '\$[0]') not in ('integer', 'real')
                   or json_type(e.value, '\$[1]') not in ('integer', 'real')
                   or json_type(e.value, '\$[2]') not in ('integer', 'real')
                   or json_type(e.value, '\$[3]') not in ('integer', 'real')
                   or json_extract(e.value, '\$[0]') < 0 or json_extract(e.value, '\$[0]') > 60
                   or json_extract(e.value, '\$[1]') < 12 or json_extract(e.value, '\$[1]') > 127
                   or json_extract(e.value, '\$[2]') <= 0 or json_extract(e.value, '\$[2]') > 60
                   or json_extract(e.value, '\$[0]') + json_extract(e.value, '\$[2]') > 60
                   or json_extract(e.value, '\$[3]') < 0 or json_extract(e.value, '\$[3]') > 1) then 'bad_events'
            else 'ok' end" 2>/dev/null)"
        [ "$check" = ok ] || refuse "${check:-bad_body}"
        # The events the engine reads are written again from the checked
        # numbers, so nothing of the page's text is in that file as it came.
        sqlite3 :memory: "select json_object('rate', $RATE, 'wave', '$wave', 'gain', 0.9, 'events', json_group_array(json_array(json_extract(e.value, '\$[0]'), json_extract(e.value, '\$[1]'), json_extract(e.value, '\$[2]'), json_extract(e.value, '\$[3]'))))
            from (select value from json_each($body, '\$.events') order by cast(key as integer)) e" >"$WORK/octave-play.seq.tmp" 2>/dev/null &&
            [ -s "$WORK/octave-play.seq.tmp" ] || refuse bad_events
        mv -f "$WORK/octave-play.seq.tmp" "$WORK/octave-play.seq"
        take_turn speaker
        t0="$(now_ms)"
        [ -n "$t0" ] || t0=0
        put_state octave-play "{\"done\":false,\"t0\":$t0}"
        start_speaker play "$WORK/octave-play.seq" "$PENT" synth seq "r=$RATE" "a4=$a4"
        printf '{"ok":true,"t0":%s}\n' "$t0"
        ;;
    octave-db)
        [ -s "$IN" ] || refuse bad_body
        mkdir -p "${DB%/*}" 2>/dev/null
        sqlite3 "$DB" 'create table if not exists kv(name text primary key, val text)' 2>/dev/null || refuse no_db
        body="cast(readfile('$IN') as text)"
        kind="$(sqlite3 :memory: "select case
            when json_type(json_extract($body, '\$.get')) = 'array' then 'get'
            when json_type(json_extract($body, '\$.set')) = 'object' then 'set'
            else 'bad' end" 2>/dev/null)"
        case "$kind" in
            get)
                sqlite3 "$DB" "select json_object('ok', json('true'), 'values', json_group_object(g.value,
                        (select json(kv.val) from kv where kv.name = g.value)))
                    from json_each($body, '\$.get') g" 2>/dev/null || refuse no_db
                ;;
            set)
                check="$(sqlite3 :memory: "select case
                    when exists(select 1 from json_each($body, '\$.set') where key glob '*[^a-z0-9_]*' or key = '' or length(key) > 40) then 'bad_key'
                    when (select coalesce(sum(length(value)), 0) from json_each($body, '\$.set')) > 6000 then 'too_big'
                    else 'ok' end" 2>/dev/null)"
                [ "$check" = ok ] || refuse "${check:-bad_body}"
                # A member's value comes unquoted unless it is an object or an
                # array, so each is put back as the JSON it was.
                sqlite3 "$DB" "insert or replace into kv(name, val)
                    select je.key, case je.type when 'object' then je.value when 'array' then je.value
                        when 'true' then 'true' when 'false' then 'false' else json_quote(je.value) end
                    from json_each($body, '\$.set') je" 2>/dev/null || refuse no_db
                printf '{"ok":true}\n'
                ;;
            *) refuse bad_body ;;
        esac
        ;;
    *) refuse bad_verb ;;
esac
