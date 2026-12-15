# radio_lib.sh: what the radio's helpers share. Sourced with `.` and never run:
# it defines functions and the variables they use. A function that returns a
# value sets r_out; POSIX sh has no local, so every name here starts with r_.
#
#   radio-state.json  $W   {"phase","station","city","name","tag","dial","fm",
#                          "idx","total","since","err"}: buffering, playing,
#                          paused, failed or idle; written whole by radio_once.sh
#                          and radio_watch.sh
#   radio-vis.json    $W   the scope's frame (pentools scope), ten a second
#   radio.cfg         $W   roam=<minutes>, hop=<count>: radio-roam writes it,
#                          radio_watch.sh reads it once a second
#   radio-<role>.pid  $W   watch, feeder, ts, curl, gst, scope: one pid each
#   radio-prefs.json  data {"city","station","roam"}: the station to offer
#   radio-recent.json data {"items":[ids]}: the ten last heard, newest first
# Variables the sourced radio_lib.sh sets are read here; shellcheck cannot see that.
# shellcheck disable=SC2034

# A command in a shell of its own that first writes its pid to the file
# named first, then becomes the command: the pid on record is the program's.
R_PID='echo $$ >"$1"; shift; exec "$@"'

# The five national stations, for a pen whose directory is missing or broken.
R_FALLBACK='{"cities":[{"id":"nat","name":"全国","py":"QG","dial":"NATIONAL","stations":[{"id":"nat-01","name":"中国之声","tag":"新闻综合","url":"https://ngcdn001.cnr.cn/live/zgzs/index.m3u8","kind":"hls"},{"id":"nat-02","name":"经济之声","tag":"财经新闻","url":"https://ngcdn001.cnr.cn/live/jjzs/index.m3u8","kind":"hls"},{"id":"nat-03","name":"音乐之声","tag":"流行音乐","url":"https://ngcdn001.cnr.cn/live/yyzs/index.m3u8","kind":"hls"},{"id":"nat-04","name":"文艺之声","tag":"小说相声","url":"https://ngcdn001.cnr.cn/live/wyzs/index.m3u8","kind":"hls"},{"id":"nat-05","name":"经典音乐","tag":"经典音乐","url":"https://ngcdn001.cnr.cn/live/dszs/index.m3u8","kind":"hls"}]}]}'

R_NL='
'
R_PRE='{"v":'

r_init() {
    W="${WORK:-/tmp/vibewand-pen-cmd}"
    mkdir -p "$W" 2>/dev/null
    PENT="${PENT:-$UNIFIED/pentools}"
    GST="${GST:-gst-launch-1.0}"
    RADIO_DATA="${RADIO_DATA:-$UNIFIED}"
    RATE="${RATE:-$(sed -n 's/^rate=//p' "$UNIFIED/audio.cfg" 2>/dev/null | head -1)}"
    case "$RATE" in ''|*[!0-9]*) RATE=16000 ;; esac
}

# ---- text in and out of JSON ----

r_ok() { printf '{"ok":true%s}\n' "${1:+,$1}"; }
r_err() { printf '{"ok":false,"error":"%s"%s}\n' "$1" "${2:+,$2}"; }

r_check_id() { # a city or station id: what may reach a command line or an SQL string
    case "$1" in ''|*[!a-z0-9-]*) return 1 ;; esac
    [ "${#1}" -le 23 ]
}

r_roam_ok() { case "$1" in 0|5|10|30) return 0 ;; esac; return 1; }

r_jget() { # r_jget <compact JSON object> <key>: r_out is the value, unquoted
    r_out=""
    r_rest="${1#*\"$2\":}"
    [ "$r_rest" != "$1" ] || return 1
    case "$r_rest" in
        \"*) r_out="${r_rest#\"}"; r_out="${r_out%%\"*}" ;;
        \[*) r_out="${r_rest%%]*}]" ;;
        *) r_out="${r_rest%%[,\}]*}" ;;
    esac
}

r_unwrap() { # r_unwrap <{"v":...}>: r_out is the JSON string, quotes and all
    r_out="${1#*"$R_PRE"}"
    r_out="${r_out%\}}"
}

# ---- the station directory, read with sqlite ----

# Each query below takes the directory as a JSON value ($1) and prints SQL.
r_q_cities() {
    printf '%s' "select json_group_array(json_object('id', json_extract(c.value, '\$.id'), 'name', json_extract(c.value, '\$.name'), 'py', json_extract(c.value, '\$.py'), 'dial', json_extract(c.value, '\$.dial'))) from json_each($1, '\$.cities') c;"
}
r_q_city() { # and the city's name as a JSON string
    printf '%s' "select json_object('v', json_extract(c.value, '\$.name')) from json_each($1, '\$.cities') c where json_extract(c.value, '\$.id') = '$2' limit 1;"
}
r_q_stations() {
    printf '%s' "select json_group_array(json_object('id', json_extract(s.value, '\$.id'), 'name', json_extract(s.value, '\$.name'), 'tag', json_extract(s.value, '\$.tag'))) from json_each($1, '\$.cities') c, json_each(c.value, '\$.stations') s where json_extract(c.value, '\$.id') = '$2' order by c.key, s.key;"
}
r_q_station() {
    printf '%s' "select json_object('url', json_extract(s.value, '\$.url'), 'name', json_object('v', json_extract(s.value, '\$.name')), 'tag', json_object('v', json_extract(s.value, '\$.tag')), 'city', json_extract(c.value, '\$.id'), 'cname', json_object('v', json_extract(c.value, '\$.name')), 'dial', json_object('v', json_extract(c.value, '\$.dial')), 'idx', s.key + 1, 'total', (select count(*) from json_each(c.value, '\$.stations')), 'cidx', c.key, 'ctotal', (select count(*) from json_each($1, '\$.cities'))) from json_each($1, '\$.cities') c, json_each(c.value, '\$.stations') s where json_extract(s.value, '\$.id') = '$2' limit 1;"
}
r_q_others() { # every station outside a city: "city station" a line
    printf '%s' "select json_extract(c.value, '\$.id') || char(32) || json_extract(s.value, '\$.id') from json_each($1, '\$.cities') c, json_each(c.value, '\$.stations') s where json_extract(c.value, '\$.id') <> '$2';"
}
r_q_named_city() { # the city whose Chinese name is the second argument
    printf '%s' "select json_object('id', json_extract(c.value, '\$.id'), 'name', json_extract(c.value, '\$.name')) from json_each($1, '\$.cities') c where json_extract(c.value, '\$.name') = '$2' limit 1;"
}
r_q_recent() { # the remembered ids with their names, in the order remembered
    printf '%s' "select json_group_array(json_object('id', r.value, 'name', json_extract(s.value, '\$.name'), 'city', json_extract(c.value, '\$.id'), 'cname', json_extract(c.value, '\$.name'))) from json_each('$2', '\$.items') r, json_each($1, '\$.cities') c, json_each(c.value, '\$.stations') s where json_extract(s.value, '\$.id') = r.value order by r.key;"
}

r_sql() { # r_sql <query function> [arguments]: r_out is its one line of output, from the directory or, when that is missing or broken, from the five national stations
    r_q="$1"
    shift
    r_dir="cast(readfile('$RADIO_DATA/radio-stations.json') as text)"
    r_out=$("$r_q" "$r_dir" "$@" | sqlite3 :memory: 2>/dev/null | head -1)
    case "$r_out" in
        ''|'[]') r_out=$("$r_q" "'$R_FALLBACK'" "$@" | sqlite3 :memory: 2>/dev/null | head -1) ;;
    esac
}

r_cities() { r_sql r_q_cities; r_out="${r_out:-[]}"; }

r_city_name() { # <city id>: r_out its name as a JSON string, empty when the id is not one or the city is not there
    r_check_id "$1" || return 1
    r_sql r_q_city "$1"
    [ -n "$r_out" ] || return 1
    r_unwrap "$r_out"
}

r_station() { # <station id>: r_sid, r_url and where it sits in the directory
    r_check_id "$1" || return 1
    r_sid="$1"
    r_sql r_q_station "$1"
    [ -n "$r_out" ] || return 1
    r_json="$r_out"
    r_jget "$r_json" url; r_url="$r_out"
    case "$r_url" in http://*|https://*) ;; *) return 1 ;; esac
    r_jget "$r_json" name; r_unwrap "$r_out"; r_name="$r_out"
    r_jget "$r_json" tag; r_unwrap "$r_out"; r_tag="$r_out"
    r_jget "$r_json" city; r_city="$r_out"
    r_jget "$r_json" cname; r_unwrap "$r_out"; r_cname="$r_out"
    r_jget "$r_json" dial; r_unwrap "$r_out"; r_dial="$r_out"
    r_jget "$r_json" idx; r_idx="$r_out"
    r_jget "$r_json" total; r_total="$r_out"
    r_jget "$r_json" cidx; r_cidx="$r_out"
    # Where the dial points: every city its own 4 MHz, the stations spread in them.
    case "$r_cidx" in ''|*[!0-9]*) r_cidx=0 ;; esac
    case "$r_idx" in ''|*[!0-9]*) r_idx=1 ;; esac
    case "$r_total" in ''|*[!0-9]*) r_total=0 ;; esac
    [ "$r_cidx" -le 4 ] || r_cidx=4
    r_fm10=$((880 + r_cidx * 40))
    if [ "$r_total" -gt 0 ]; then
        r_fm10=$((r_fm10 + (2 * r_idx - 1) * 36 / (2 * r_total)))
    fi
    r_fm="${r_fm10%?}.${r_fm10#"${r_fm10%?}"}"
}

r_city_by_name() { # <city name in Chinese>: r_city_id and r_city_zh, or nothing when the directory has no such city
    r_sql r_q_named_city "$1"
    [ -n "$r_out" ] || return 1
    r_json="$r_out"
    r_jget "$r_json" id; r_city_id="$r_out"
    r_jget "$r_json" name; r_city_zh="$r_out"
}

r_pick_other() { # <city id>: r_pick_city and r_pick_id, a random station of another city
    r_check_id "$1" || return 1
    r_sql r_q_others "$1"
    [ -n "$r_out" ] || return 1
    r_pick=$(printf '%s\n' "$r_out" | awk 'BEGIN { srand() } { l[NR] = $0 } END { print l[int(rand() * NR) + 1] }')
    r_pick_city="${r_pick%% *}"
    r_pick_id="${r_pick#* }"
}

# ---- the state file ----

r_state_load() { # the state file into r_st_*: an empty phase when there is none
    r_st_phase="" r_st_station="" r_st_city="" r_st_name='""' r_st_tag='""' r_st_dial='""'
    r_st_fm="0" r_st_idx="0" r_st_total="0" r_st_since="0" r_st_err=""
    [ -r "$W/radio-state.json" ] || return 0
    read -r r_line <"$W/radio-state.json" || return 0
    r_jget "$r_line" phase && r_st_phase="$r_out"
    r_jget "$r_line" station && r_st_station="$r_out"
    r_jget "$r_line" city && r_st_city="$r_out"
    r_jget "$r_line" name && r_st_name="\"$r_out\""
    r_jget "$r_line" tag && r_st_tag="\"$r_out\""
    r_jget "$r_line" dial && r_st_dial="\"$r_out\""
    r_jget "$r_line" fm && r_st_fm="${r_out:-0}"
    r_jget "$r_line" idx && r_st_idx="${r_out:-0}"
    r_jget "$r_line" total && r_st_total="${r_out:-0}"
    r_jget "$r_line" since && r_st_since="${r_out:-0}"
    r_jget "$r_line" err && r_st_err="$r_out"
}

r_state_write() {
    printf '{"phase":"%s","station":"%s","city":"%s","name":%s,"tag":%s,"dial":%s,"fm":%s,"idx":%s,"total":%s,"since":%s,"err":"%s"}\n' \
        "$r_st_phase" "$r_st_station" "$r_st_city" "$r_st_name" "$r_st_tag" "$r_st_dial" "$r_st_fm" "$r_st_idx" "$r_st_total" "$r_st_since" "$r_st_err" \
        >"$W/radio-state.json.tmp" && mv -f "$W/radio-state.json.tmp" "$W/radio-state.json"
}

r_state_phase() { # <phase> [err]: the state file with another phase, the rest as it was
    r_state_load
    r_st_phase="$1"
    r_st_err="${2:-}"
    r_state_write
}

r_state_station() { # <station id> <phase>: the state file for that station
    r_station "$1" || return 1
    r_state_here "$2"
}

r_state_here() { # <phase>: the state file for the station r_station last looked up
    r_st_phase="$1" r_st_station="$r_sid" r_st_city="$r_city" r_st_name="$r_name" r_st_tag="$r_tag" r_st_dial="$r_dial"
    r_st_fm="$r_fm" r_st_idx="$r_idx" r_st_total="$r_total" r_st_since="$(date +%s)" r_st_err=""
    r_state_write
}

r_state_turn() { # <from> <to>: the phase becomes <to> when the file still says <from>
    r_state_load
    [ "$r_st_phase" = "$1" ] || return 1
    r_st_phase="$2"
    r_state_write
}

# ---- the control file, the preferences, the remembered stations ----

r_cfg_write() { # <roam minutes> <hop count>
    printf 'roam=%s\nhop=%s\n' "$1" "$2" >"$W/radio.cfg.tmp" && mv -f "$W/radio.cfg.tmp" "$W/radio.cfg"
}

r_cfg_get() { # <key>: r_out is its value, empty when there is no file or no such key
    r_out=""
    [ -r "$W/radio.cfg" ] || return 0
    while read -r r_l; do
        case "$r_l" in "$1="*) r_out="${r_l#*=}" ;; esac
    done <"$W/radio.cfg"
}

r_save() { # r_save <name.json> <text>: whole, into the radio's data directory
    printf '%s\n' "$2" >"$RADIO_DATA/$1.tmp" && mv -f "$RADIO_DATA/$1.tmp" "$RADIO_DATA/$1"
}

r_prefs_load() { # r_p_city, r_p_station, r_p_roam; what is not saved is the default
    r_p_city=nat r_p_station="" r_p_roam=0
    [ -r "$RADIO_DATA/radio-prefs.json" ] || return 0
    read -r r_line <"$RADIO_DATA/radio-prefs.json" || return 0
    r_jget "$r_line" city && r_check_id "$r_out" && r_p_city="$r_out"
    r_jget "$r_line" station && r_check_id "$r_out" && r_p_station="$r_out"
    r_jget "$r_line" roam && r_roam_ok "$r_out" && r_p_roam="$r_out"
    return 0
}

r_prefs_save() { r_save radio-prefs.json "{\"city\":\"$r_p_city\",\"station\":\"$r_p_station\",\"roam\":$r_p_roam}"; }

r_recent_load() { # r_recent: the remembered ids, newest first, one a line
    r_recent=""
    [ -r "$RADIO_DATA/radio-recent.json" ] || return 0
    read -r r_line <"$RADIO_DATA/radio-recent.json" || return 0
    r_jget "$r_line" items || return 0
    r_recent=$(printf '%s\n' "$r_out" | tr -d '[]"' | tr ',' "$R_NL" | awk 'NF && !seen[$0]++')
}

r_recent_push() { # <station id>: first among the ten remembered, then saved
    r_recent_load
    r_rest="$1"
    [ -z "$r_recent" ] || r_rest="$1$R_NL$r_recent"
    r_items="" r_seen=" " r_n=0
    while [ -n "$r_rest" ] && [ "$r_n" -lt 10 ]; do
        case "$r_rest" in
            *"$R_NL"*) r_id="${r_rest%%"$R_NL"*}"; r_rest="${r_rest#*"$R_NL"}" ;;
            *) r_id="$r_rest"; r_rest="" ;;
        esac
        case "$r_seen" in *" $r_id "*) continue ;; esac
        r_check_id "$r_id" || continue
        r_seen="$r_seen$r_id "
        r_items="$r_items\"$r_id\","
        r_n=$((r_n + 1))
    done
    r_save radio-recent.json "{\"items\":[${r_items%,}]}"
    r_recent_load
}

r_recent_json() { # r_out: the remembered stations as a JSON array, with names while the directory has them
    r_recent_load
    [ -n "$r_recent" ] || { r_out="[]"; return 0; }
    r_items=$(printf '%s\n' "$r_recent" | awk '{ printf "%s\"%s\"", sep, $0; sep = "," }')
    r_sql r_q_recent "{\"items\":[$r_items]}"
    r_out="${r_out:-[]}"
}

# ---- the processes ----

r_running() { # <pid>: running, and not a zombie waiting to be reaped
    kill -0 "$1" 2>/dev/null || return 1
    # The state letter in /proc/<pid>/stat tells a zombie. Not the size of
    # cmdline: /proc files read but have the size 0, so -s says no for a
    # living process (measured on the pen, 2026-12-15: the chain was stopped
    # as dead every second).
    [ ! -d /proc ] || [ "$(sed -n 's/.*) \([A-Z]\) .*/\1/p' "/proc/$1/stat" 2>/dev/null)" != Z ]
}

r_cmdline() { # <pid>: r_out is the command line of that process, one line; empty when there is none
    if [ -r "/proc/$1/cmdline" ]; then
        r_out=$(tr '\0' ' ' <"/proc/$1/cmdline")
    else
        r_out=$(ps -o command= -p "$1" 2>/dev/null)
    fi
}

r_pid_is() { # <pid> <pattern on the command line>: that pid is still the program it was
    r_cmdline "$1"
    [ -n "$r_out" ] || return 1
    printf '%s\n' "$r_out" | awk -v re="$2" '$0 ~ re { ok = 1 } END { exit ok ? 0 : 1 }'
}

r_role_pid() { # <watch|feeder|curl|ts|gst|scope>: r_out is that pid, empty when its file is gone, the process ended or the pid is somebody else's now
    case "$1" in
        watch) r_f=radio-watch.pid; r_re='radio_watch[.]sh' ;;
        feeder) r_f=radio-feeder.pid; r_re='radio_hls[.]sh' ;;
        curl) r_f=radio-curl.pid; r_re='(^|[ /])curl([ ]|$)' ;;
        gst) r_f=radio-gst.pid; r_re='fdsink fd=1' ;;
        scope) r_f=radio-scope.pid; r_re=' scope .*radio-vis[.]json' ;;
        ts) r_f=radio-ts.pid; r_re=' ts auto=' ;;
        *) return 1 ;;
    esac
    r_out=""
    [ -r "$W/$r_f" ] || return 0
    read -r r_out <"$W/$r_f" || r_out=""
    case "$r_out" in ''|*[!0-9]*) r_out="" ;; esac
    [ -n "$r_out" ] || return 0
    r_pid="$r_out"
    r_pid_is "$r_pid" "$r_re" && r_out="$r_pid" || r_out=""
}

# Between the feeder and the player stands the engine's ts: the pen's GStreamer
# (1.14.4) cannot demux a transport stream without clock references, which the
# national and the Beijing stations are (measured 2026-12-15), so the packets
# are taken apart before the decoder and it gets bare AAC frames; a stream
# that is not a transport stream passes through it unchanged.
#
# What the player is asked for, after its program: the stream on stdin, two
# megabytes of queue (a short gap in the download never reaches the speaker),
# the decoder, the sound as S16 LE mono on the way to ALSA and to the scope.
# The caps filter is S16LE: the name gst-launch links with. S16_LE, the name
# aplay takes, it refuses.
R_GST_HEAD="-q fdsrc ! queue2 max-size-bytes=2097152 ! decodebin ! audioconvert ! audioresample !"
R_GST_TAIL="! tee name=t t. ! queue ! alsasink t. ! queue ! fdsink fd=1"

r_chain_start() { # <url>: the feeder, the player and the scope in one pipe, left behind (their parent exits at once: no zombie waits on this shell); each writes its pid on the way in. Their input is the watcher's, which is nothing
    rm -f "$W/radio-vis.json" "$W/radio-feeder.pid" "$W/radio-ts.pid" "$W/radio-gst.pid" "$W/radio-scope.pid" "$W/radio-curl.pid"
    (
        sh -c "$R_PID" sh "$W/radio-feeder.pid" "$UNIFIED/radio_hls.sh" "$1" "$W" |
        sh -c "$R_PID" sh "$W/radio-ts.pid" "$PENT" ts auto=1 |
        sh -c "$R_PID" sh "$W/radio-gst.pid" "$GST" $R_GST_HEAD "audio/x-raw,format=S16LE,rate=$RATE,channels=1" $R_GST_TAIL |
        sh -c "$R_PID" sh "$W/radio-scope.pid" "$PENT" scope "r=$RATE" bands=32 frame=5 "o=$W/radio-vis.json" >>"$W/radio.log" 2>&1 &
    )
    r_n=0
    while [ "$r_n" -lt 100 ]; do
        if [ -s "$W/radio-feeder.pid" ] && [ -s "$W/radio-ts.pid" ] && [ -s "$W/radio-gst.pid" ] && \
           [ -s "$W/radio-scope.pid" ]; then return 0; fi
        sleep 0.02
        r_n=$((r_n + 1))
    done
    return 1
}

# Ends what no pid file names any more, in this radio only: a shell the feeder
# forked for a poll, or a chain that outlived its watcher. The command lines
# of the feeder, the watcher and the scope name the work directory; another
# radio, in another directory, is not touched. The player is reached through
# its pid file alone.
r_sweep() {
    # names(): the line holds the work directory, as a whole path
    for r_p in $(ps -ef 2>/dev/null | awk -v me="$$" -v w="$W" '
        function names() { return index($0, w "/") || index($0, w " ") || substr($0, length($0) - length(w) + 1) == w }
        names() && $2 != me && ($0 ~ /radio_hls[.]sh/ || $0 ~ / scope .*radio-vis[.]json/ || $0 ~ /radio_watch[.]sh/) { print $2 }'); do
        kill -CONT "$r_p" 2>/dev/null
        kill -TERM "$r_p" 2>/dev/null
    done
}

r_chain_stop() { # [watch]: the player first (the scope then reads the end of its input), then the feeder, its curl and what they started; with "watch" the watcher too. The watcher itself calls this without it
    r_pids="" r_gst=""
    for r_which in gst scope ts feeder curl ${1:-}; do
        r_role_pid "$r_which"
        [ -n "$r_out" ] || continue
        r_pids="$r_pids$r_out "
        [ "$r_which" != gst ] || r_gst="$r_out"
    done
    # and what those started: a sink the player opened, a shell the feeder forked for a poll
    r_pids="$r_pids$(ps -ef 2>/dev/null | awk -v list="$r_pids" '
        BEGIN { n = split(list, p, " "); for (i = 1; i <= n; i++) if (p[i] != "") parent[p[i]] = 1 }
        ($3 in parent) && !($2 in parent) { print $2 }')"
    # A player that is paused is stopped, and a stopped process cannot be ended.
    for r_p in $r_pids; do kill -CONT "$r_p" 2>/dev/null; done
    [ -z "$r_gst" ] || kill -TERM "$r_gst" 2>/dev/null
    for r_p in $r_pids; do kill -TERM "$r_p" 2>/dev/null; done
    r_n=0
    while [ "$r_n" -lt 40 ]; do
        r_alive=0
        for r_p in $r_pids; do r_running "$r_p" && r_alive=1; done
        [ "$r_alive" -eq 1 ] || break
        sleep 0.05
        r_n=$((r_n + 1))
    done
    for r_p in $r_pids; do r_running "$r_p" && kill -KILL "$r_p" 2>/dev/null; done
    r_sweep
    rm -f "$W/radio-feeder.pid" "$W/radio-ts.pid" "$W/radio-curl.pid" "$W/radio-gst.pid" "$W/radio-scope.pid"
    [ -z "${1:-}" ] || rm -f "$W/radio-watch.pid"
    rm -f "$W/radio-vis.json" "$W/radio-seen" "$W/radio-seen.2" "$W/radio-seen.skip"
    rm -f "$W/radio-playlist.tmp" "$W/radio-queue.tmp" "$W/radio-seg."* "$W/radio-head."*
}

r_halt() { # nothing of the radio runs and the state file says idle
    r_chain_stop watch
    rm -f "$W/radio.cfg"
    r_state_phase idle ""
}
