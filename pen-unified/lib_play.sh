#!/bin/sh
# lib_play.sh <work-directory> <file> <id> <rate> <channels> <start-frame>
# [total-frames] — the sound's owner while one track plays.
#
# lib_once.sh lib-play leaves it behind, with the chain it keeps:
#
#   mpg123 -q -s [-k <start>] <file> 2>player.log | aplay -q -D default -t raw -f S16_LE -r <rate> -c <ch>
#
# and returns at once. Once a second this script reads the decoder's last
# line on its stderr (mpg123 -v: "> 0345+0422  00:08.01+00:09.79 --- ...")
# and writes player-state.json whole: the phase, the frame and the place in
# time. So the page reads one small file and nobody else polls the decoder.
#
#   phase playing   the chain runs
#   phase paused    the decoder is stopped (SIGSTOP): aplay plays what it
#                   holds and then waits. lib-resume continues the decoder.
#                   Only the decoder is held, never aplay: an aplay held and
#                   continued underruns (measured on the pen, 2026-12-16:
#                   "underrun!!! (at least 1098.938 ms long)").
#   phase stopped   aplay was ended by somebody else (the pen's silence:
#                   stop_speech.sh kills every aplay before another sound).
#                   The frame is written into prefs.json for this track, and
#                   a tap goes on from there.
#   phase idle      the track ran to its end: the place is forgotten
#   phase failed    the decoder ended before its first frame, or at once
#
# With the mode `one` the track is played again from its head when it ends.
# With `list` and `shuffle` lib_once.sh chooses the next one (lib-step), so
# this script writes idle and exits, and the page asks for the next.
#
#   TICK  seconds between two looks (default 1; the tests shorten it)
# Variables the caller lib_once.sh sets are read here; shellcheck cannot see that.
# shellcheck disable=SC2034
set -u

W="${1:?usage: lib_play.sh <work> <file> <id> <rate> <channels> <start-frame> [total-frames]}"
w_file="${2:?}"
w_id="${3:?}"
w_rate="${4:?}"
w_ch="${5:?}"
w_start="${6:-0}"
w_total="${7:-0}"

UNIFIED="${UNIFIED:-$(cd "$(dirname "$0")" && pwd)}"
LIB_DIR="${LIB_DIR:-/mnt/sdcard/vibewand/music}"
MPG="${MPG:-mpg123}"
APLAY="${APLAY:-aplay}"
PREFS="$LIB_DIR/prefs.json"
STATE="$W/player-state.json"
LOG="$W/player.log"
CTRL="$W/player.ctrl"
DECFILE="$W/player-dec.pid"
PLAYFILE="$W/player-play.pid"
TICK="${TICK:-1}"

R_PID='echo $$ >"$1"; shift; exec "$@"'

w_state() {   # w_state <phase> <pos> <total> <bitrate> <err>
    printf '{"ok":true,"phase":"%s","id":"%s","pos":%s,"total":%s,"bitrate":%s,"since":%s,"err":"%s"}\n' \
        "$1" "$w_id" "$2" "${3:-$w_total}" "${4:-0}" "$(date +%s)" "${5:-}" >"$STATE.tmp" 2>/dev/null \
        && mv -f "$STATE.tmp" "$STATE"
}

# The only way out: the pid files go, so no caller believes a player is there
w_exit() {
    rm -f "$DECFILE" "$PLAYFILE" "$W/player.pid"
    exit "$1"
}

w_running() {
    kill -0 "$1" 2>/dev/null || return 1
    [ ! -d /proc ] || [ "$(sed -n 's/.*) \([A-Z]\) .*/\1/p' "/proc/$1/stat" 2>/dev/null)" != Z ]
}

# The last progress line of the decoder: frame done, frames left, time done, bitrate
w_progress() {   # sets w_pos w_left w_kbps
    w_pos="" w_left="" w_kbps=""
    [ -s "$LOG" ] || return 0
    line=$(tr '\r' '\n' <"$LOG" | grep '^> ' | tail -1)
    [ -n "$line" ] || return 0
    rest=${line#> }
    w_pos=${rest%%+*}
    rest=${rest#*+}
    w_left=${rest%% *}
    case "$w_pos$w_left" in ''|*[!0-9]*) w_pos="" w_left="" ;; esac
    # the line pads its numbers (092): a leading zero is read as octal by sh, so it goes
    w_pos=$(printf '%s' "$w_pos" | sed 's/^0*//'); w_pos=${w_pos:-0}
    w_left=$(printf '%s' "$w_left" | sed 's/^0*//'); w_left=${w_left:-0}
    w_kbps=$(printf '%s' "$line" | sed -n 's/.* \([0-9][0-9]*\) kb\/s.*/\1/p' | head -1)
    case "$w_kbps" in ''|*[!0-9]*) w_kbps=0 ;; esac
}

w_ctrl() {   # what lib_once.sh asked for in the control file, then the file goes
    [ -r "$CTRL" ] || { printf ''; return 0; }
    read -r c <"$CTRL" 2>/dev/null
    rm -f "$CTRL"
    printf '%s' "${c:-}"
}

# The chain, in one subshell so that the pipe is between them; both ends
# ignore the hangup (under adb the shell that started them is hung up when
# its call ends) and write their pid on the way in. The decoder's stderr is
# the log this script reads the place from. Their stdin is nothing.
rm -f "$DECFILE" "$PLAYFILE" "$CTRL" "$W/player.fail"
echo $$ >"$W/player.pid"
(
    sh -c "$R_PID" sh "$DECFILE" "$MPG" -q -s -v ${w_start:+-k "$w_start"} "$w_file" </dev/null 2>"$LOG" \
        | sh -c "$R_PID" sh "$PLAYFILE" "$APLAY" -q -D default -t raw -f S16_LE -r "$w_rate" -c "$w_ch"
) >/dev/null 2>&1 </dev/null &
w_chain=$!
# Up to five seconds of the clock for both pids: on a busy pen each look costs
# a process, and a count runs out before the programs are in.
w_waited=$(date +%s)
while [ "$(( $(date +%s) - w_waited ))" -lt 5 ] && { [ ! -s "$DECFILE" ] || [ ! -s "$PLAYFILE" ]; }; do
    sleep 0.05
done
[ -s "$DECFILE" ] && [ -s "$PLAYFILE" ] || { echo "the chain did not start" >"$W/player.fail"; w_state failed 0 "$w_total" 0 no_chain; w_exit 1; }
w_dec=$(cat "$DECFILE")
w_play=$(cat "$PLAYFILE")

w_pos=0 w_left="" w_kbps=0 w_paused=0 w_stopped=0
# The decoder must show a first line: one that ended before it could not play
# this file, and that is a failure, not a track that ran to its end.
w_waited=$(date +%s)
while [ "$(( $(date +%s) - w_waited ))" -lt 5 ] && ! w_running "$w_dec" && [ ! -s "$LOG" ]; do
    sleep 0.1
done
w_progress
if ! w_running "$w_dec" && [ -z "$w_pos" ]; then
    w_reason=$(tr '\r' '\n' <"$LOG" | grep -v '^>' | grep -v '^$' | tail -1 | cut -c1-80)
    w_state failed 0 "$w_total" 0 "decoder"
    kill -TERM "$w_play" 2>/dev/null
    echo "$w_reason" >"$W/player.fail"
    w_exit 1
fi

while w_running "$w_dec"; do
    sleep "$TICK"
    c=$(w_ctrl)
    case "$c" in
        pause) [ "$w_paused" = 0 ] && { kill -STOP "$w_dec" 2>/dev/null; w_paused=1; } ;;
        resume) [ "$w_paused" = 1 ] && { kill -CONT "$w_dec" 2>/dev/null; w_paused=0; } ;;
    esac
    w_progress
    if ! w_running "$w_play"; then
        # aplay is gone while the decoder is still at work. With frames left
        # this is the pen's silence (stop_speech.sh ends every aplay before
        # another sound); with none left the track simply ran to its end.
        if [ "${w_left:-0}" -gt 0 ]; then
            kill -TERM "$w_dec" 2>/dev/null
            w_stopped=1
            break
        fi
    fi
    w_pos=${w_pos:-$w_start}
    if [ "$w_paused" = 1 ]; then
        w_state paused "$w_pos"
    else
        # the length is the file's, given by the caller: from the middle of a
        # file the decoder counts the place from where it started
        w_len=${w_total:-0}
        [ "$w_len" -gt 0 ] 2>/dev/null || w_len=$(( w_pos + ${w_left:-0} ))
        w_state playing "$w_pos" "$w_len" "$w_kbps"
    fi
done

kill -CONT "$w_dec" 2>/dev/null
wait "$w_dec" 2>/dev/null
[ -z "$w_pos" ] || [ "$w_stopped" = 1 ] || w_progress   # the last line of a track that ran to its end
w_pos=${w_pos:-$w_start}
if [ "$w_stopped" = 1 ]; then
    "$SH" "$UNIFIED/lib_once.sh" lib-remember "$w_id" "$w_pos" >/dev/null 2>&1
    w_state stopped "$w_pos" "${w_total:-$(( w_pos + ${w_left:-0} ))}" "$w_kbps"
elif [ "$w_paused" = 1 ]; then
    w_state paused "$w_pos"
else
    w_state idle "$w_pos" "${w_total:-$w_pos}" "$w_kbps"
fi
w_exit 0
