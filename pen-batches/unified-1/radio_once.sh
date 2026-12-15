#!/bin/sh
# radio_once.sh <verb> [argument] — the radio (城市之声 · 城市电台) behind
# pen_cmd.sh, as docs/research/plays/radio.md tells it.
#
# A request body, when the hook saved one, is in $WORK/<verb>.in; an
# argument on the command line comes first. Every answer is one JSON line
# of at most 8 KB. The pipeline is never this script's: radio-start leaves
# radio_watch.sh behind and returns at once, so the radio keeps playing
# when the page that started it is gone.
#
#   radio-cities          {"ok":true,"cities":[{"id","name","py","dial"}]}
#   radio-list    <city>  {"ok":true,"city","name","stations":[{"id","name","tag"}]}
#                         the saved city when no city is given
#   radio-start   <station>
#                         {"ok":true,"changed","phase"}: what played is
#                         stopped and this one starts; the same station
#                         already on is "changed":false and is left alone
#   radio-stop            {"ok":true,"phase":"idle"}
#   radio-pause           {"ok":true,"phase":"paused"}: the player, the feeder
#                         and its curl are stopped (SIGSTOP)
#   radio-resume          {"ok":true,"phase":"playing"}: they go on (SIGCONT)
#   radio-state           the state file as it is
#   radio-prefs           {"ok":true,"city","station","roam","recent":[...]}
#   radio-save    <JSON>  {"city","station","roam"}: each one given replaces
#                         the saved one
#   radio-recent  <station>
#                         the station first among the ten remembered; the
#                         answer is {"ok":true,"items":[...]} as radio-prefs has
#   radio-roam    <minutes|next>
#                         0, 5, 10 or 30 minutes between two random stations
#                         of other cities; next changes now
#   radio-geoip           {"ok":true,"city","name"}: the city of the pen's
#                         public address, by radio_geoip.sh
#
# A refusal is {"ok":false,"error":"<why>"}: bad_id, bad_roam, bad_json,
# no_such_city, no_such_station, not_playing, not_paused, geo_failed.
# Variables the sourced radio_lib.sh sets are read here; shellcheck cannot see that.
# shellcheck disable=SC2034,SC2154
set -u

UNIFIED="$(cd "$(dirname "$0")" && pwd)"
. "$UNIFIED/radio_lib.sh"
r_init

verb="${1:-radio-state}"
case "$verb" in
    # With files named on the command line it reads those instead of the network.
    radio-geoip) exec "$UNIFIED/radio_geoip.sh" "${2:-}" "${3:-}" ;;
esac

body="${2:-}"
if [ -z "$body" ] && [ -r "$W/$verb.in" ]; then
    body=$(tr -d '\n\r\t' <"$W/$verb.in")
fi

case "$verb" in
    radio-cities)
        r_cities
        r_ok "\"cities\":$r_out"
        ;;
    radio-list)
        r_city_id="$body"
        if [ -z "$r_city_id" ]; then
            r_prefs_load
            r_city_id="$r_p_city"
        fi
        r_check_id "$r_city_id" || { r_err bad_id; exit 0; }
        r_city_name "$r_city_id" || { r_err no_such_city; exit 0; }
        r_name="$r_out"
        r_sql r_q_stations "$r_city_id"
        r_ok "\"city\":\"$r_city_id\",\"name\":$r_name,\"stations\":${r_out:-[]}"
        ;;
    radio-start)
        r_check_id "$body" || { r_err bad_id; exit 0; }
        r_station "$body" || { r_err no_such_station; exit 0; }
        r_state_load
        r_role_pid watch
        case "$r_st_phase" in buffering|playing|paused) ;; *) r_st_phase="" ;; esac
        if [ -n "$r_st_phase" ] && [ -n "$r_out" ] && [ "$r_st_station" = "$body" ]; then
            r_ok "\"changed\":false,\"phase\":\"$r_st_phase\""
            exit 0
        fi
        r_halt
        r_prefs_load
        r_p_city="$r_city" r_p_station="$body"
        r_prefs_save
        r_state_here buffering
        r_cfg_write "$r_p_roam" 0
        "$UNIFIED/radio_watch.sh" "$W" "$body" >>"$W/radio.log" 2>&1 </dev/null &
        echo $! >"$W/radio-watch.pid"
        r_ok '"changed":true,"phase":"buffering"'
        ;;
    radio-stop)
        r_halt
        r_ok '"phase":"idle"'
        ;;
    radio-pause)
        r_state_load
        case "$r_st_phase" in playing|buffering) ;; *) r_err not_playing; exit 0 ;; esac
        # The player first, then the feeder: a stopped feeder starts no curl.
        r_role_pid gst
        r_gst="$r_out"
        r_role_pid feeder
        r_feeder="$r_out"
        [ -n "$r_gst" ] && [ -n "$r_feeder" ] || { r_err not_playing; exit 0; }
        kill -STOP "$r_gst"
        r_role_pid ts; [ -z "$r_out" ] || kill -STOP "$r_out"
        kill -STOP "$r_feeder"
        r_role_pid curl
        [ -z "$r_out" ] || kill -STOP "$r_out"
        r_state_phase paused
        r_ok '"phase":"paused"'
        ;;
    radio-resume)
        r_state_load
        case "$r_st_phase" in
            playing) r_ok '"phase":"playing"' ;;
            paused)
                r_role_pid gst; [ -z "$r_out" ] || kill -CONT "$r_out"
                r_role_pid ts; [ -z "$r_out" ] || kill -CONT "$r_out"
                r_role_pid feeder; [ -z "$r_out" ] || kill -CONT "$r_out"
                r_role_pid curl; [ -z "$r_out" ] || kill -CONT "$r_out"
                r_state_phase playing
                r_ok '"phase":"playing"'
                ;;
            *) r_err not_paused ;;
        esac
        ;;
    radio-state)
        if [ -r "$W/radio-state.json" ]; then cat "$W/radio-state.json"; else r_err no_state; fi
        ;;
    radio-prefs)
        r_prefs_load
        r_recent_json
        r_ok "\"city\":\"$r_p_city\",\"station\":\"$r_p_station\",\"roam\":$r_p_roam,\"recent\":$r_out"
        ;;
    radio-save)
        r_body=$(printf '%s' "$body" | sed "s/'/''/g")
        r_got=$(sqlite3 :memory: "select json_object('city', json_extract('$r_body', '\$.city'), 'station', json_extract('$r_body', '\$.station'), 'roam', json_extract('$r_body', '\$.roam')) where json_valid('$r_body')")
        [ -n "$r_got" ] || { r_err bad_json; exit 0; }
        r_prefs_load
        r_jget "$r_got" city
        case "$r_out" in
            ''|null) ;;
            *)
                r_city_id="$r_out"
                r_check_id "$r_city_id" || { r_err bad_id; exit 0; }
                r_city_name "$r_city_id" || { r_err no_such_city; exit 0; }
                r_p_city="$r_city_id"
                ;;
        esac
        r_jget "$r_got" station
        case "$r_out" in
            ''|null) ;;
            *)
                r_v="$r_out"
                r_check_id "$r_v" || { r_err bad_id; exit 0; }
                r_station "$r_v" || { r_err no_such_station; exit 0; }
                r_p_station="$r_v"
                ;;
        esac
        r_jget "$r_got" roam
        case "$r_out" in ''|null) ;; *) r_roam_ok "$r_out" || { r_err bad_roam; exit 0; }; r_p_roam="$r_out" ;; esac
        r_prefs_save
        r_ok "\"city\":\"$r_p_city\",\"station\":\"$r_p_station\",\"roam\":$r_p_roam"
        ;;
    radio-recent)
        if [ -n "$body" ]; then
            r_check_id "$body" || { r_err bad_id; exit 0; }
            r_station "$body" || { r_err no_such_station; exit 0; }
            r_recent_push "$body"
        fi
        r_recent_json
        r_ok "\"items\":$r_out"
        ;;
    radio-roam)
        case "$body" in
            0|5|10|30)
                r_prefs_load
                r_p_roam="$body"
                r_prefs_save
                r_cfg_get hop
                r_cfg_write "$body" "${r_out:-0}"
                r_ok "\"roam\":$body"
                ;;
            next)
                r_cfg_get hop
                [ -n "$r_out" ] || { r_err not_playing; exit 0; }
                r_hop=$((r_out + 1))
                r_cfg_get roam
                r_cfg_write "$r_out" "$r_hop"
                r_ok "\"roam\":${r_out:-0},\"hop\":$r_hop"
                ;;
            *) r_err bad_roam ;;
        esac
        ;;
    *) r_err unknown_verb ;;
esac
