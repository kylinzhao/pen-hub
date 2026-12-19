#!/bin/sh
# games_once.sh <game-start|game-stop|game-calib|game-db> — the helper of the
# games, behind pen_cmd.sh. The body of the request is in $WORK/<verb>.in, where
# the hook put it (docs/research/plays/games.md §5).
#
#   game-start    {"id":"<id>","latency":<ms>,"hint":"ears"|"light"|"full"}
#                 {"ok":true,"t0":<ms>} at once, and the round runs on: pengame
#                 writes $WORK/game.json. {"ok":false,"error":"busy"} while a
#                 round or a calibration runs, {"ok":false,"error":"no_score"}
#                 for an id that is not a name in games/index.json,
#                 {"ok":false,"error":"no_engine"} when the engine is gone
#                 before it could write its first line (no key device, a score
#                 it refuses): it writes that line before any sound.
#   game-stop     —   {"ok":true} once nothing of the round runs: aplay first,
#                 then the engine, by their pids. A calibration too.
#   game-calib    {"bpm":100,"seconds":10,"latency":<ms>}   {"ok":true}; a
#                 round that runs is stopped first, and the result comes in
#                 $WORK/game-calib.json. Without a latency the one in the
#                 database is used.
#   game-db       {"get":[key,…]} → {"ok":true,"values":{…}}, a missing key
#                 being null; {"set":{key:value,…}} → {"ok":true,"values":{…}},
#                 the values as they are stored (sqlite: $GAMES_DB). The keys
#                 are latency, hint, last:<kind>, best:<id>.
#
# While a round runs the engine holds the side keys (grab=1): no other program
# hears them, so only one of it may run, and a round is never started over
# another. The hint is the page's business: it is checked here and not passed
# on. Every field of a body is checked against what it may be before any of it
# reaches a command line, and the score is named by its id in the index and
# nothing else.
set -u

UNIFIED="$(cd "$(dirname "$0")" && pwd)"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
GAME="${GAME:-$UNIFIED/pengame}"
APLAY="${APLAY:-aplay}"
DB="${GAMES_DB:-/userdata/vibewand/games/games.db}"
KEYS=/dev/input/event2

mkdir -p "$WORK" 2>/dev/null

verb="${1:-}"
IN="$WORK/$verb.in"
PID="$WORK/game.pid"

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

# A body that is not JSON is the caller's mistake before any of its fields is.
json_body() {
    [ -s "$IN" ] && [ "$(sqlite3 :memory: "select json_valid(cast(readfile('$IN') as text))" 2>/dev/null)" = 1 ]
}

field() { # field <json path>: the body's value there, '' when the body has none
    [ -s "$IN" ] || return 0
    sqlite3 :memory: "select coalesce(json_extract(cast(readfile('$IN') as text), '$1'), '')" 2>/dev/null
}

whole() { # whole <value> <min> <max>: a whole number, a minus in front allowed, in the range
    case "$1" in -*) w="${1#-}" ;; *) w="$1" ;; esac
    case "$w" in ''|*[!0-9]*) return 1 ;; esac
    [ "$1" -ge "$2" ] && [ "$1" -le "$3" ]
}

# zombie <pid>: a program that has exited and is waiting for the shell that
# holds the pipeline to take notice of it. It is still in the table, so kill -0
# finds it; the table tells (Linux, as the pen: /proc; a Mac: ps).
zombie() {
    if [ -r "/proc/$1/stat" ]; then
        read -r st <"/proc/$1/stat" 2>/dev/null || return 1
        st="${st##*) }"
        [ "${st%% *}" = Z ]
    else
        st="$(ps -o state= -p "$1" 2>/dev/null | tr -d ' ')"
        case "$st" in Z*) return 0 ;; esac
        return 1
    fi
}

alive() { kill -0 "$1" 2>/dev/null && ! zombie "$1"; }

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

# stop_round: ends the pipeline behind $PID and returns once it and the shell
# that holds it are gone. aplay first, as games.md §5 says: the speaker is let
# go while the engine can still write its last state; then the engine, which
# fades out in 60 ms and exits 0 on SIGTERM, and is made to if it does not.
# The shell that holds the pipeline takes the pid file with it.
stop_round() {
    [ -s "$PID" ] || { rm -f "$PID"; return 1; }
    kill_tag "$PID" a
    wait_gone "$PID" a 10
    kill_tag "$PID" a KILL
    wait_gone "$PID" a 10
    kill_tag "$PID" g
    wait_gone "$PID" g 30
    kill_tag "$PID" g KILL
    wait_gone "$PID" g 10
    wait_gone "$PID" w 10
    kill_tag "$PID" w KILL
    rm -f "$PID"
    return 0
}

# A program of the pipeline notes its own pid with its role (g the engine, a
# aplay) and becomes itself, so the pid stays true. $$ in a ( ) group is this
# helper's pid, which is why each program starts through its own sh. The words
# after the script are the pid file, the role, a file for its standard input
# (or -), then the program. The shell that holds a pipeline is w.
# shellcheck disable=SC2016
SPAWN='echo "$1 $$" >>"$0"; i="$2"; shift 2; [ "$i" = - ] || exec "$@" <"$i"; exec "$@"'

# The programs of a pipeline note their pids as they start, a moment later. The
# verb answers once the file holds them all, so a stop that follows at once, or
# a crash of the page that started them, still finds something to end.
wait_pids() { # wait_pids <how many programs>
    n=0
    while [ "$n" -lt 25 ]; do
        lines="$(wc -l <"$PID" 2>/dev/null)"
        [ "${lines:-0}" -ge "$1" ] && return 0
        sleep 0.02
        n=$((n + 1))
    done
}

# start_game <the engine's words...>: a pipeline left behind, the engine into
# aplay; the state file is wiped by the verb before, so a page never reads the
# last round's
start_game() {
    rm -f "$PID"
    (
        sh -c "$SPAWN" "$PID" g - "$GAME" "$@" |
            sh -c "$SPAWN" "$PID" a - "$APLAY" -q -D default -f S16_LE -r 16000 -c 1 -t raw
        rm -f "$PID"
    ) >"$WORK/game.log" 2>&1 </dev/null &
    echo "w $!" >>"$PID"
    wait_pids 3
}

running() { live_tag "$PID" agw; }

# The engine writes its first line before any sound. Gone without one, it
# could not start (measured with its host build: without the key device it
# exits 2 and says nothing), and a page would wait for a line that never
# comes. So the verb waits for that line, a second and a half at most, and
# answers no_engine when the engine is gone first: a program may take a
# moment to start, and its line, not its pid, says that it did.
engine_lives() { # engine_lives <the state file>
    n=0
    while [ ! -s "$1" ] && live_tag "$PID" g && [ "$n" -lt 75 ]; do
        sleep 0.02
        n=$((n + 1))
    done
    [ -s "$1" ] && return 0
    stop_round
    refuse no_engine
}

# db_values <get|set> <the column that names a key>: the values as they are
# stored, under their names, a missing one null. A value comes back in its own
# type: a number a number, a text a text, an object an object.
db_values() { # (a get lists the names in an array, a set in an object)
    sqlite3 "$DB" "select json_object('ok', json('true'), 'values', json_group_object($2,
            (select json_extract('{\"v\":' || kv.val || '}', '\$.v') from kv where kv.name = $2)))
        from json_each($body, '\$.$1') g" 2>/dev/null
}

case "$verb" in
    game-start)
        json_body || refuse bad_body
        id="$(field '$.id')"
        case "$id" in
            ''|*[!a-z0-9-]*) refuse bad_id ;;
        esac
        [ "${#id}" -le 40 ] || refuse bad_id
        # A score is named by its id in the index, and the path is built from
        # that and nothing else.
        known="$(sqlite3 :memory: "select count(*) from json_each(cast(readfile('$UNIFIED/games/index.json') as text)) where json_extract(value, '\$.id') = '$id'" 2>/dev/null)"
        [ "$known" = 1 ] && [ -r "$UNIFIED/games/scores/$id.json" ] || refuse no_score
        latency="$(field '$.latency')"
        # 456 is how long the sound took on the pen (games.md §13, P2).
        [ -n "$latency" ] || latency=456
        whole "$latency" -300 600 || refuse bad_latency
        hint="$(field '$.hint')"
        [ -n "$hint" ] || hint=light
        case "$hint" in
            ears|light|full) ;;
            *) refuse bad_hint ;;
        esac
        running && refuse busy
        stop_round
        t0="$(now_ms)"
        [ -n "$t0" ] || t0=0
        # -t raw: aplay would otherwise read a header off the top of the sound.
        rm -f "$WORK/game.json"
        start_game run "score=$UNIFIED/games/scores/$id.json" "latency=$latency" "o=$WORK/game.json" grab=1 "keys=$KEYS"
        engine_lives "$WORK/game.json"
        printf '{"ok":true,"t0":%s}\n' "$t0"
        ;;
    game-stop)
        stop_round
        printf '{"ok":true}\n'
        ;;
    game-calib)
        json_body || refuse bad_body
        bpm="$(field '$.bpm')"
        [ -n "$bpm" ] || bpm=100
        whole "$bpm" 40 208 || refuse bad_bpm
        seconds="$(field '$.seconds')"
        [ -n "$seconds" ] || seconds=10
        whole "$seconds" 3 30 || refuse bad_seconds
        latency="$(field '$.latency')"
        if [ -z "$latency" ]; then
            latency=456
            if [ -r "$DB" ]; then
                kept="$(sqlite3 "$DB" "select val from kv where name = 'latency'" 2>/dev/null)"
                whole "${kept:-}" -300 600 && latency="$kept"
            fi
        fi
        whole "$latency" -300 600 || refuse bad_latency
        # The speaker is one thing: a round that runs gives way to the click.
        stop_round
        rm -f "$WORK/game-calib.json"
        start_game calib "bpm=$bpm" "seconds=$seconds" "latency=$latency" "o=$WORK/game-calib.json" grab=1 "keys=$KEYS"
        engine_lives "$WORK/game-calib.json"
        printf '{"ok":true}\n'
        ;;
    game-db)
        json_body || refuse bad_body
        mkdir -p "${DB%/*}" 2>/dev/null
        sqlite3 "$DB" 'create table if not exists kv(name text primary key, val text)' 2>/dev/null || refuse no_db
        body="cast(readfile('$IN') as text)"
        kind="$(sqlite3 :memory: "select case
            when json_type(json_extract($body, '\$.get')) = 'array' then 'get'
            when json_type(json_extract($body, '\$.set')) = 'object' then 'set'
            else 'bad' end" 2>/dev/null)"
        # A key is latency, hint, the last score of a kind, or the best of a
        # score (a get lists the names in an array, a set in an object). A
        # primitive is read through json_each's atom: its value column carries
        # SQLite's JSON mark, and length() would take a plain word for JSON.
        name=je.key
        [ "$kind" != get ] || name=je.atom
        check="$(sqlite3 :memory: "select case
            when '$kind' not in ('get', 'set') then 'bad_body'
            when exists(select 1 from json_each($body, '\$.$kind') je where not (
                $name in ('latency', 'hint')
                or ($name glob 'last:*' and substr($name, 6) <> '' and substr($name, 6) not glob '*[^a-z]*')
                or ($name glob 'best:*' and substr($name, 6) <> ''
                    and substr($name, 6) not glob '*[^a-z0-9-]*' and length($name) <= 46))) then 'bad_key'
            when exists(select 1 from json_each($body, '\$.set') je where je.key = 'latency'
                and (je.type <> 'integer' or je.atom < -300 or je.atom > 600)) then 'bad_latency'
            when exists(select 1 from json_each($body, '\$.set') je where je.key = 'hint'
                and (je.type <> 'text' or je.atom not in ('ears', 'light', 'full'))) then 'bad_hint'
            when exists(select 1 from json_each($body, '\$.set') je where je.key glob 'last:*'
                and (je.type <> 'text' or je.atom = '' or length(je.atom) > 40 or je.atom glob '*[^a-z0-9-]*')) then 'bad_last'
            when exists(select 1 from json_each($body, '\$.set') je where je.key glob 'best:*'
                and je.type not in ('object', 'null')) then 'bad_best'
            when (select coalesce(sum(length(je.value)), 0) from json_each($body, '\$.set') je) > 6000 then 'too_big'
            else 'ok' end" 2>/dev/null)"
        [ "$check" = ok ] || refuse "${check:-bad_body}"
        if [ "$kind" = set ]; then
            sqlite3 "$DB" "insert or replace into kv(name, val)
                select je.key, case je.type when 'object' then je.value when 'array' then je.value
                    when 'true' then 'true' when 'false' then 'false' when 'null' then 'null'
                    when 'integer' then je.atom when 'real' then je.atom else json_quote(je.atom) end
                from json_each($body, '\$.set') je" 2>/dev/null || refuse no_db
            name=g.key
        else
            name=g.atom
        fi
        # The values as they are stored, under their names, a missing one null:
        # a number a number, a text a text, an object an object.
        sqlite3 "$DB" "select json_object('ok', json('true'), 'values', json_group_object($name,
                (select json_extract('{\"v\":' || kv.val || '}', '\$.v') from kv where kv.name = $name)))
            from json_each($body, '\$.$kind') g" 2>/dev/null || refuse no_db
        ;;
    *) refuse bad_verb ;;
esac
