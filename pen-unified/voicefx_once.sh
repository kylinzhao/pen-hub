#!/bin/sh
# voicefx_once.sh <verb> — 百变声灵, the voice changer of the music room
# (docs/research/plays/voicefx.md).
#
# A take of at most 7 s is recorded with arecord and rendered offline by
# pentools into thirteen voices. Playing a voice is aplay on one file, so
# switching voice is only another file.
#
# A verb answers one line of JSON on stdout and returns at once. libqthook.so's
# popen() reads that stdout until it closes, so whatever keeps running (the
# recorder, the level sampler, the player, its watcher, the render loop) is
# started detached, with its output thrown away.
#
#   vfx-start   "N"  stop whatever ran; a new take: arecord and the level sampler
#   vfx-stop         end the take. Under 5200 bytes is no_speech. The selected
#                    voice is rendered and played; the other twelve follow
#   vfx-play    "N"  play voice N of the take, waiting at most 4 s for its file
#   vfx-pause        hold the player (kill -STOP)
#   vfx-resume       let it sound again (kill -CONT)
#   vfx-discard      back to nothing: the take and every process of this play go.
#                    The page sends it from the hold on the button
#   vfx-cleanup      the same, for the page being left
#   vfx-state        the state file, for a page that cannot GET /state/vfx
#
# A body is in $WORK/<verb>.in: a character id, 1 to 13. It is checked there
# and never reaches a command line in any other form.
#
# Under $W (RAM; /tmp/vibewand-pen-cmd on the pen):
#   vfx.json     the state, one line, replaced whole: state idle|recording|
#                playing|paused|ended, char, level (while recording), ready
#                (how many voices are rendered) and have (which ones, their
#                ids), dur (seconds of the current file)
#   vfx/rec.wav  the take. Its header's sizes are wrong until arecord closes it
#   vfx/v<N>.wav a rendered voice. It has its name only once it is whole
#   vfx/char     the selected id
#   vfx/mode vfx/dur   what the verbs last decided. Every writer of vfx.json
#                (a verb, the sampler, the watcher) builds its line from these
#                files again, so no write of another is lost
#   vfx/rec.pid vfx/lvl.pid vfx/play.pid vfx/render.pid  what runs, a pid a line
set -u

UNIFIED="$(cd "$(dirname "$0")" && pwd)"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
PENT="${PENT:-$UNIFIED/pentools}"
ARECORD="${ARECORD:-arecord}"
APLAY="${APLAY:-aplay}"
RATE=$(sed -n 's/^rate=//p' "$UNIFIED/audio.cfg" 2>/dev/null | head -n 1)
case "$RATE" in ''|*[!0-9]*) RATE=16000 ;; esac

N_VOICES=13
TAKE_S=7
MIN_BYTES=$((RATE * 65 / 200)) # 5200 at 16 kHz: a sixth of a second is not a take
DIR="$WORK/vfx"
STATE="$WORK/vfx.json"
REC="$DIR/rec.wav"
CHARS="$DIR/char"
MODE="$DIR/mode"
DURS="$DIR/dur"
REC_PID="$DIR/rec.pid"
LVL_PID="$DIR/lvl.pid"
PLAY_PID="$DIR/play.pid"
RENDER_PID="$DIR/render.pid"

V_CHAR=1
V_LEVEL=0
V_DUR=0
V_READY=0
V_HAVE="" # the ids of the rendered voices, comma apart
V_HAD=0 # something of this play was still running when the verb began

say() { printf '%s\n' "$1"; }

# What pentools answered, when it is a plain number; empty when it answered
# anything else or could not read the file. pentools level and pentools info
# each answer one line, so the first line is the whole answer. sed and not the
# sqlite3 of the other helpers: this runs sixteen times a second, for a number.
level_of() { "$PENT" level tail_ms=200 2>/dev/null <"$1" | sed -n 's/.*"level":\([0-9][0-9.]*\).*/\1/p;q'; }
dur_of() { "$PENT" info 2>/dev/null <"$1" | sed -n 's/.*"dur":\([0-9][0-9.]*\).*/\1/p;q'; }

cur_char() { # the id the take was recorded for, else the first character
    V_CHAR=$(cat "$CHARS" 2>/dev/null)
    case "$V_CHAR" in
        [1-9]|1[0-3]) ;;
        *) V_CHAR=1 ;;
    esac
}

count_ready() { # V_READY and V_HAVE: the voices of this take that are rendered
    V_READY=0
    V_HAVE=""
    cr_i=1
    while [ "$cr_i" -le "$N_VOICES" ]; do
        if [ -f "$DIR/v$cr_i.wav" ]; then
            V_READY=$((V_READY + 1))
            V_HAVE="$V_HAVE${V_HAVE:+,}$cr_i"
        fi
        cr_i=$((cr_i + 1))
    done
    return 0
}

set_mode() { # set_mode <state>: what a verb decided, for whoever writes next
    printf '%s\n' "$1" >"$MODE" 2>/dev/null
}

write_state() { # write_state [dur]: vfx.json, whole, from what is on disk
    ws_mode=$(cat "$MODE" 2>/dev/null)
    case "$ws_mode" in
        idle|recording|playing|paused|ended) ;;
        *) ws_mode=idle ;;
    esac
    ws_dur="${1:-$(cat "$DURS" 2>/dev/null)}"
    ws_level=$V_LEVEL
    case "$ws_dur" in ''|*[!0-9.]*) ws_dur=0 ;; esac
    case "$ws_level" in ''|*[!0-9.]*) ws_level=0 ;; esac
    count_ready
    printf '{"ok":true,"state":"%s","char":%s,"level":%s,"ready":%s,"have":[%s],"dur":%s}\n' \
        "$ws_mode" "$V_CHAR" "$ws_level" "$V_READY" "$V_HAVE" "$ws_dur" >"$STATE.tmp" 2>/dev/null
    mv -f "$STATE.tmp" "$STATE" 2>/dev/null
}

stop_file() { # stop_file <pid file>: its processes end, and are waited for; the file goes
    sf_pids="$(cat "$1" 2>/dev/null)"
    rm -f "$1"
    [ -n "$sf_pids" ] || return 1
    V_HAD=1
    # A held player (-STOP) has to run before it can take the end: -CONT first.
    kill -CONT $sf_pids 2>/dev/null
    kill -TERM $sf_pids 2>/dev/null
    sf_n=0
    while [ "$sf_n" -lt 25 ]; do
        sf_live=0
        for sf_p in $sf_pids; do
            kill -0 "$sf_p" 2>/dev/null && sf_live=1
        done
        [ "$sf_live" = 0 ] && return 0
        sleep 0.02
        sf_n=$((sf_n + 1))
    done
    kill -KILL $sf_pids 2>/dev/null
    return 0
}

stop_sampler() { # the sampler loop; an engine call left in it ends by itself (a short reading of the take)
    # No sweep of the engine by name: the radio's scope and the tuner's meter are
    # pentools too, and they belong to their own plays.
    stop_file "$LVL_PID"
    return 0
}

stop_rec() { # the recorder: arecord ends its WAV when it is told to end
    stop_file "$REC_PID"
    killall -q arecord 2>/dev/null && V_HAD=1
    return 0
}

stop_play() { # the player and its watcher (one file, a line each), then any other player
    stop_file "$PLAY_PID"
    killall -q aplay 2>/dev/null && V_HAD=1
    return 0
}

stop_render() { # the loop that renders the voices nobody listens to yet
    stop_file "$RENDER_PID"
    return 0
}

running() { # running <pid file>: whether the process it names still exists
    kill -0 "$(cat "$1" 2>/dev/null)" 2>/dev/null
}

render_voice() { # render_voice <id>: v<id>.wav from the take, whole or not there; 1 when pentools refused
    rn_out="$DIR/v$1.wav"
    [ -s "$rn_out" ] && return 0
    if "$PENT" fx "$1" "r=$RATE" 2>/dev/null <"$REC" >"$rn_out.tmp" && [ -s "$rn_out.tmp" ]; then
        mv -f "$rn_out.tmp" "$rn_out"
        return 0
    fi
    rm -f "$rn_out.tmp"
    return 1
}

start_sampler() { # the level and the length of the growing take, eight times a second
    ( sr_pid=$(cat "$REC_PID" 2>/dev/null)
      while kill -0 "$sr_pid" 2>/dev/null; do
          V_LEVEL=$(level_of "$REC")
          V_DUR=$(dur_of "$REC")
          write_state "$V_DUR"
          sleep 0.12
      done
      # The recorder ended by itself (the 7 s cap): nothing of the take runs any more.
      rm -f "$LVL_PID" "$REC_PID" ) >/dev/null 2>&1 </dev/null &
    printf '%s\n' "$!" >"$LVL_PID"
}

start_watcher() { # start_watcher <pid of the player>: "ended" once it is gone; `ready` until then
    ( wv_ready=$V_READY
      while kill -0 "$1" 2>/dev/null; do
          count_ready
          if [ "$V_READY" != "$wv_ready" ]; then
              wv_ready=$V_READY
              write_state
          fi
          sleep 0.1
      done
      printf 'ended\n' >"$MODE"
      count_ready
      write_state
      rm -f "$PLAY_PID" ) >/dev/null 2>&1 </dev/null &
}

play_voice() { # play_voice <id>: v<id>.wav through aplay now, its watcher behind; 1 when the player died at once
    set_mode playing
    V_DUR=$(dur_of "$DIR/v$1.wav")
    case "$V_DUR" in ''|*[!0-9.]*) V_DUR=0 ;; esac
    printf '%s\n' "$V_DUR" >"$DURS"
    count_ready
    "$APLAY" -q -D default >/dev/null 2>&1 <"$DIR/v$1.wav" &
    pv_ap=$!
    start_watcher "$pv_ap"
    printf '%s\n%s\n' "$pv_ap" "$!" >"$PLAY_PID"
    write_state
    sleep 0.1
    if ! kill -0 "$pv_ap" 2>/dev/null; then
        # aplay went at once: the speaker is busy or gone. The take is still there to replay.
        stop_play
        set_mode ended
        write_state
        say '{"ok":false,"error":"no_speaker"}'
        return 1
    fi
    return 0
}

start_render() { # the voices not rendered yet, in id order, behind the one that plays
    ( rv_i=1
      while [ "$rv_i" -le "$N_VOICES" ]; do
          [ ! -s "$DIR/v$rv_i.wav" ] && [ -s "$REC" ] && render_voice "$rv_i"
          rv_i=$((rv_i + 1))
      done
      rm -f "$RENDER_PID" ) >/dev/null 2>&1 </dev/null &
    printf '%s\n' "$!" >"$RENDER_PID"
}

# The id a verb was sent: 1 to 13, or nothing.
body_id() {
    bi=$(cat "$WORK/$verb.in" 2>/dev/null)
    case "$bi" in
        [1-9]|1[0-3]) printf '%s' "$bi" ;;
        *) return 1 ;;
    esac
}

verb="${1:-}"
case "$verb" in
    vfx-start|vfx-stop|vfx-play|vfx-pause|vfx-resume|vfx-discard|vfx-cleanup) ;;
    vfx-state)
        if [ -s "$STATE" ]; then cat "$STATE"; else say '{"ok":false,"state":"idle"}'; fi
        exit 0
        ;;
    *)
        say '{"ok":false,"error":"unknown_verb"}'
        exit 0
        ;;
esac

[ -n "$WORK" ] && [ "$WORK" != "/" ] && mkdir -p "$WORK" 2>/dev/null || {
    say '{"ok":false,"error":"bad_work"}'
    exit 0
}

case "$verb" in
    vfx-start)
        id=$(body_id) || { say '{"ok":false,"error":"bad_char"}'; exit 0; }
        stop_sampler
        stop_rec
        stop_play
        stop_render
        # The microphone and the speaker are one codec (RK817): a beat after any sound.
        [ "$V_HAD" = 0 ] || sleep 0.3
        rm -rf "$DIR" 2>/dev/null
        mkdir -p "$DIR" 2>/dev/null || { say '{"ok":false,"error":"bad_work"}'; exit 0; }
        V_CHAR=$id
        V_LEVEL=0
        V_READY=0
        V_HAVE=""
        printf '%s\n' "$id" >"$CHARS"
        set_mode recording
        "$ARECORD" -q -D default -f S16_LE -r "$RATE" -c 1 -d "$TAKE_S" "$REC" >/dev/null 2>&1 </dev/null &
        printf '%s\n' "$!" >"$REC_PID"
        start_sampler
        sleep 0.15
        if ! running "$REC_PID"; then
            # arecord went at once: the microphone is busy or gone.
            stop_sampler
            stop_rec
            rm -rf "$DIR" 2>/dev/null
            write_state
            say '{"ok":false,"error":"no_mic"}'
            exit 0
        fi
        write_state
        say "{\"ok\":true,\"state\":\"recording\",\"char\":$id}"
        ;;
    vfx-stop)
        cur_char
        stop_sampler
        stop_rec
        stop_play
        sleep 0.3
        size=0
        if [ -s "$REC" ]; then
            size=$(wc -c <"$REC" 2>/dev/null | tr -d ' ')
            case "$size" in ''|*[!0-9]*) size=0 ;; esac
        fi
        if [ "$size" -lt "$MIN_BYTES" ]; then
            rm -rf "$DIR" 2>/dev/null
            write_state
            say '{"ok":false,"error":"no_speech"}'
            exit 0
        fi
        set_mode idle
        write_state
        if ! render_voice "$V_CHAR"; then
            rm -rf "$DIR" 2>/dev/null
            write_state
            say '{"ok":false,"error":"render_failed"}'
            exit 0
        fi
        play_voice "$V_CHAR" || exit 0
        start_render
        say "{\"ok\":true,\"state\":\"playing\",\"char\":$V_CHAR,\"dur\":$V_DUR,\"ready\":$V_READY}"
        ;;
    vfx-play)
        id=$(body_id) || { say '{"ok":false,"error":"bad_char"}'; exit 0; }
        [ -s "$REC" ] || { say '{"ok":false,"error":"not_ready"}'; exit 0; }
        # A voice still being rendered is worth four seconds. What plays now goes on until then.
        pv_n=0
        while [ ! -s "$DIR/v$id.wav" ] && running "$RENDER_PID" && [ "$pv_n" -lt 40 ]; do
            sleep 0.1
            pv_n=$((pv_n + 1))
        done
        [ -s "$DIR/v$id.wav" ] || { say '{"ok":false,"error":"not_ready"}'; exit 0; }
        stop_play
        V_CHAR=$id
        printf '%s\n' "$id" >"$CHARS"
        play_voice "$id" || exit 0
        say "{\"ok\":true,\"state\":\"playing\",\"char\":$id,\"dur\":$V_DUR}"
        ;;
    vfx-pause|vfx-resume)
        pr_ap=$(sed -n 1p "$PLAY_PID" 2>/dev/null)
        if [ -z "$pr_ap" ] || ! kill -0 "$pr_ap" 2>/dev/null; then
            say '{"ok":false,"error":"not_playing"}'
            exit 0
        fi
        if [ "$verb" = vfx-pause ]; then
            kill -STOP "$pr_ap"
            set_mode paused
            write_state
            say '{"ok":true,"state":"paused"}'
        else
            kill -CONT "$pr_ap"
            set_mode playing
            write_state
            say '{"ok":true,"state":"playing"}'
        fi
        ;;
    vfx-discard|vfx-cleanup)
        cur_char
        stop_sampler
        stop_rec
        stop_play
        stop_render
        rm -rf "$DIR" 2>/dev/null
        write_state
        say '{"ok":true,"state":"idle"}'
        ;;
esac
exit 0
