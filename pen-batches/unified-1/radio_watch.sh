#!/bin/sh
# radio_watch.sh <work-directory> <station-id> — the radio's supervisor.
# radio-start leaves it behind, with the chain it keeps alive:
#
#   radio_hls.sh <url> | pentools ts auto=1 | gst-launch-1.0 ... ! alsasink ... ! fdsink fd=1 | pentools scope
#
# Once a second it looks at the chain's four pids, at radio-state.json and
# at the scope's frame (radio-vis.json: a new "seq" is sound flowing). A
# member that ended, a frame that stops coming for 10 seconds (15 while the
# state is buffering) or a feeder that gave up costs one failure: the chain
# is stopped and 2, 5 and 10 seconds later started again. After the third
# the state says failed and this exits. A minute of sound clears the count.
# While the state says paused (radio-pause stopped the player and the
# feeder) only the pids are looked at. The first frame of a chain puts the
# station among the ten remembered.
#
# It roams too. With roam > 0 in radio.cfg (radio-roam) it changes to a
# random station of another city after that many minutes of sound, and at
# once when radio-roam next raises the hop count there.
#
#   RADIO_MINUTE  seconds to a roaming minute (default 60; the tests shorten it)
#   RADIO_TRACE   with any number in it, every command the watcher runs goes
#                 into <work-directory>/radio-trace.log
# Variables the sourced radio_lib.sh sets are read here; shellcheck cannot see that.
# shellcheck disable=SC2034,SC2154
set -u

WORK="${1:?usage: radio_watch.sh <work-directory> <station-id>}"
w_id="${2:?usage: radio_watch.sh <work-directory> <station-id>}"
UNIFIED="$(cd "$(dirname "$0")" && pwd)"
. "$UNIFIED/radio_lib.sh"
r_init
case "${RADIO_TRACE:-0}" in ''|*[!0-9]*|0) ;; *) exec 2>"$W/radio-trace.log"; set -x ;; esac
r_check_id "$w_id" || exit 2
echo $$ >"$W/radio-watch.pid"
r_cfg_get hop
w_hop_seen="$r_out"
w_minute="${RADIO_MINUTE:-60}"
case "$w_minute" in ''|*[!0-9]*|0) w_minute=60 ;; esac

w_fails=0 w_roamable=1
while :; do
    if ! r_station "$w_id"; then
        r_chain_stop
        r_state_phase failed bad_station
        rm -f "$W/radio-watch.pid"
        exit 1
    fi
    : >"$W/radio.log"
    # w_hop: the station is to change, and the chain is not at fault
    w_hop=0 w_stale=0 w_wait=0 w_stable=0 w_play_s=0 w_roam=0 w_pushed=0 w_seq=""
    if r_chain_start "$r_url"; then
        read -r w_ts <"$W/radio-ts.pid"
        read -r w_gst <"$W/radio-gst.pid"
        read -r w_feeder <"$W/radio-feeder.pid"
        read -r w_scope <"$W/radio-scope.pid"
        r_state_here buffering
        while :; do
            sleep 1
            r_cfg_get roam
            case "$r_out" in ''|*[!0-9]*) ;; *) w_roam="$r_out" ;; esac
            r_cfg_get hop
            if [ -n "$r_out" ] && [ "$r_out" != "$w_hop_seen" ]; then
                w_hop_seen="$r_out"
                w_hop=1
                break
            fi
            r_state_load
            case "$r_st_phase" in
                idle|failed) r_chain_stop; rm -f "$W/radio-watch.pid"; exit 0 ;;
            esac
            if ! r_running "$w_ts" || ! r_running "$w_gst" || ! r_running "$w_feeder" || \
                ! r_running "$w_scope"; then break; fi
            # A frame of the scope that was not there at the last look: sound is flowing.
            r_fresh=0 r_line=""
            # The frame has no line end, so read says it failed: the line is there all the same.
            [ -r "$W/radio-vis.json" ] && read -r r_line <"$W/radio-vis.json"
            r_jget "$r_line" seq
            case "$r_out" in
                ''|*[!0-9]*) ;;
                *) [ "$r_out" != "$w_seq" ] && r_fresh=1; w_seq="$r_out" ;;
            esac
            if [ "$r_fresh" -eq 1 ] && [ "$w_pushed" -eq 0 ]; then
                w_pushed=1
                r_recent_push "$w_id" >/dev/null 2>&1
            fi
            case "$r_st_phase" in
                buffering)
                    if [ "$r_fresh" -eq 1 ]; then
                        r_state_turn buffering playing
                        w_stable=0
                    else
                        w_wait=$((w_wait + 1))
                        if [ "$w_wait" -ge 15 ]; then break; fi
                    fi
                    ;;
                playing)
                    if [ "$r_fresh" -eq 1 ]; then
                        w_stale=0
                        w_stable=$((w_stable + 1))
                        [ "$w_stable" -lt 60 ] || w_fails=0
                        if [ "$w_roam" -gt 0 ] && [ "$w_roamable" -eq 1 ]; then
                            w_play_s=$((w_play_s + 1))
                            if [ "$w_play_s" -ge $((w_roam * w_minute)) ]; then w_hop=1; break; fi
                        fi
                    else
                        w_stale=$((w_stale + 1))
                        if [ "$w_stale" -ge 10 ]; then break; fi
                    fi
                    ;;
                paused) ;;
            esac
        done
    fi
    r_chain_stop
    if [ "$w_hop" -eq 1 ]; then
        if r_pick_other "$r_city"; then
            w_id="$r_pick_id"
        else
            w_roamable=0
        fi
        continue
    fi
    w_fails=$((w_fails + 1))
    if [ "$w_fails" -gt 3 ]; then
        r_state_phase failed restarts
        rm -f "$W/radio-watch.pid"
        exit 1
    fi
    r_state_turn playing buffering
    r_state_turn paused buffering
    case "$w_fails" in
        1) w_backoff=2 ;;
        2) w_backoff=5 ;;
        *) w_backoff=10 ;;
    esac
    sleep "$w_backoff"
done
