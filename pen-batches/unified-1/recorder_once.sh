#!/bin/sh
# recorder_once.sh <verb> [id] — 录音笔 on the pen: a recording is an MP3 with a
# line in <REC_DIR>/index.tsv, and at most one runs at a time. The answer is one
# line of JSON.
#
#   rec-start    arecord piped into lame, into <REC_DIR>/<id>.mp3 (16 kHz mono,
#                32 kbps), and returns at once.
#   rec-stop     stops it, waits for lame, and adds its line.
#   rec-state    whether one runs and for how long, what is filed, how much room
#                is left, and whether the share server runs.
#   rec-list     the newest 60 recordings, newest first.
#   rec-delete   removes the recording named in the body (or in the argument).
#   rec-share-on | rec-share-off   sharehttpd, for a phone on the pen's Wi-Fi.
#
# A recording runs exactly while one of the pids in $WORK/rec.pid is alive:
# arecord and lame. The line is <id>\t<file>\t<start>\t<dur>\t<bytes>, oldest
# first, and index.tsv is only ever replaced whole. Everything that outlives a
# call runs detached from its stdio, so libqthook.so's popen() never waits on it.
#
# The recordings live on /mnt/sdcard, the 2.9 GB partition of the pen's 8 GB;
# /userdata, where everything else of pen-hub is, holds 504 MB (batch storage-1,
# 2026-12-17). /userdata/vibewand/recordings stayed behind as a link to it, so
# anything that still names the old path finds the files.
set -u

UNIFIED="${UNIFIED:-$(cd "$(dirname "$0")" && pwd)}"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
REC_DIR="${REC_DIR:-/mnt/sdcard/vibewand/recordings}"
MEMO_DIR="${MEMO_DIR:-/userdata/vibewand/memos}"   # 语音速记 keeps its marks here
ARECORD="${ARECORD:-arecord}"
LAME="${LAME:-lame}"
DATE="${DATE:-date}"
DF="${DF:-df}"
IPCMD="${IPCMD:-ip}"
IW="${IW:-iw}"
SHAREHTTPD="${SHAREHTTPD:-$UNIFIED/sharehttpd}"
SHARE_PAGE="${SHARE_PAGE:-$UNIFIED/share-index.html}"
SHARE_PORT="${SHARE_PORT:-80}"
SHARE_IDLE="${SHARE_IDLE:-900}"
MUSIC_LIB="${MUSIC_LIB:-/mnt/sdcard/vibewand/music}"   # 我的音乐's folder: given to the server when it is there
SPACE_WATCH="${SPACE_WATCH:-10}"   # seconds between two looks at the room left
PROC="${PROC:-/proc}"           # where a pid says which program it is
PIDOF="${PIDOF:-pidof}"
FLOCK="${FLOCK:-flock}"
URANDOM="${URANDOM:-/dev/urandom}"   # the share token is not worked out from the clock
SETTLE="${SETTLE:-0.3}"              # seconds before a start is believed: a busy microphone fails at once

FRAME=144                      # bytes of one MP3 frame at 32 kbps and 16 kHz: less is no audio
FREE_MIN=20480                 # KB left under which no recording starts, and one ends
LIST_MAX=60                    # the hook answers at most 8 KB
IDPAT='[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]'
GOOD="^${IDPAT}"'\t[^\t]+\t[0-9]+\t[0-9]+\t[0-9]+$'
INDEX="$REC_DIR/index.tsv"
PIDFILE="$WORK/rec.pid"
IDFILE="$WORK/rec.id"
STARTFILE="$WORK/rec.start"
SHARE_PID="$WORK/share.pid"
SHARE_IP="$WORK/share.ip"
SHARE_TOKEN="$WORK/share.token"
FILED_ID=""                          # the recording the prologue just filed, for rec-stop to report

ARECORD_NAME="${ARECORD##*/}"
LAME_NAME="${LAME##*/}"
SHARE_NAME="${SHAREHTTPD##*/}"

answer() { printf '%s\n' "$1"; exit 0; }
stopped_by_itself() {   # what rec-stop answers when the recording ended just before the tap
    [ -n "$FILED_ID" ] \
        && answer "{\"ok\":true,\"id\":\"$FILED_ID\",\"dur\":$FILED_DUR,\"bytes\":$FILED_BYTES}"
    answer '{"ok":false,"error":"not_recording"}'
}
alive() { kill -0 "$1" 2>/dev/null; }
is_ours() {   # is_ours <pid> <program>: a live pid whose first word names our program.
              # A pid is reused once its process is gone; a stale file must never
              # make this helper signal, or wait on, somebody else's process.
    [ -n "$1" ] && alive "$1" && [ -r "$PROC/$1/cmdline" ] \
        && tr '\0' '\n' <"$PROC/$1/cmdline" | head -n 1 | grep -q "$2"
}
now() { "$DATE" +%s; }
size_of() { wc -c 2>/dev/null <"$1" | tr -d ' '; }
free_kb() { v=$("$DF" -k "$REC_DIR" 2>/dev/null | awk 'NR == 2 { print $4 + 0 }'); printf '%s' "${v:-0}"; }
on_root_fs() { [ "$("$DF" -k "$REC_DIR" 2>/dev/null | awk 'NR == 2 { print $1 }')" = "/dev/root" ]; }
wlan_ip() {   # wlan0's IPv4 address, the field after "inet"; nothing when it is off Wi-Fi
    "$IPCMD" -4 -o addr show wlan0 2>/dev/null \
        | awk '{ for (i = 1; i < NF; i++) if ($i == "inet") { split($(i + 1), a, "/"); print a[1]; exit } }'
}
filed() {   # how many recordings are filed and their bytes: "count bytes"
    awk -F'\t' -v good="$GOOD" '$0 ~ good { n++; b += $5 } END { print n + 0, b + 0 }' "$INDEX"
}

recording() {   # a recording runs while its arecord does, and until its lame has
                # written the last frame: before that the file is not whole
    is_ours "$(head -n 1 "$PIDFILE" 2>/dev/null)" "$ARECORD_NAME" \
        || is_ours "$(tail -n 1 "$PIDFILE" 2>/dev/null)" "$LAME_NAME"
}

add_line() (   # add_line <id> <start> <dur> <bytes>: replace the index under its lock
    "$FLOCK" -x 9 || exit 1
    [ -f "$REC_DIR/$1.mp3" ] || exit 1
    if awk -F'\t' -v id="$1" '$1 != id' "$INDEX" >"$INDEX.$$" &&
        printf '%s\t%s.mp3\t%s\t%s\t%s\n' "$1" "$1" "$2" "$3" "$4" >>"$INDEX.$$" &&
        mv -f "$INDEX.$$" "$INDEX"; then
        exit 0
    fi
    rm -f "$INDEX.$$"
    exit 1
) 9>>"$REC_DIR/index.lock"

file_recording() {   # file_recording <id> [<start>]: the line of a recording that has
                      # stopped. With its start the length is the clock's, without it
                      # the file's own: start is its mtime, the length its bytes.
                      # Less than a frame came out: no line, and the file goes.
    file="$REC_DIR/$1.mp3"
    BYTES=$(size_of "$file")
    [ -n "$BYTES" ] && [ "$BYTES" -ge "$FRAME" ] || { rm -f "$file"; return 1; }
    stamp=$("$DATE" -r "$file" +%s)
    case "$stamp" in ''|*[!0-9]*) stamp=$(now) ;; esac
    if [ -n "${2:-}" ]; then
        DUR=$((stamp - $2))
    else
        DUR=$((BYTES * 8 / 32000))
    fi
    add_line "$1" "${2:-$stamp}" "$DUR" "$BYTES"
}

adopt() {   # an .mp3 with no line (the pen died while recording) gets one from the file
    recording && return 0
    for f in "$REC_DIR"/*.mp3; do
        [ -e "$f" ] || continue
        base=${f##*/}
        base=${base%.mp3}
        # Only a file named the way this helper names one is a recording.
        printf '%s\n' "$base" | grep -Eq "^(${IDPAT}|memo-${IDPAT}-[a-f0-9]{16})$" || continue
        awk -F'\t' -v id="$base" '$1 == id { found = 1 } END { exit !found }' "$INDEX" 2>/dev/null \
            || file_recording "$base" || :
    done
    return 0
}

server_pids() {   # the share server by the pid this helper wrote down, and by its name:
                   # a pid file that was lost must not leave a server nobody can stop
    p=$(cat "$SHARE_PID" 2>/dev/null)
    [ -n "$p" ] && printf '%s\n' "$p"
    "$PIDOF" "$SHARE_NAME" 2>/dev/null
    return 0
}

sharing() {
    for p in $(server_pids); do
        is_ours "$p" "$SHARE_NAME" && return 0
    done
    return 1
}

share_off() {
    for p in $(server_pids); do
        is_ours "$p" "$SHARE_NAME" && kill "$p" 2>/dev/null
    done
    rm -f "$SHARE_PID" "$SHARE_IP" "$SHARE_TOKEN"
    return 0
}

share_on() {   # the server on the pen's Wi-Fi address: 0 it serves, 1 no address, 2 no server
    ip=$(wlan_ip)
    if sharing; then
        [ -n "$ip" ] && [ "$(cat "$SHARE_IP" 2>/dev/null)" = "$ip" ] && return 0
        share_off
    fi
    [ -n "$ip" ] || return 1
    [ -x "$SHAREHTTPD" ] || return 2
    "$IW" dev wlan0 set power_save off >/dev/null 2>&1 || :
    token=$(printf '%08d' $(( $(head -c 4 "$URANDOM" | cksum | cut -d' ' -f1) % 100000000 )))
    printf '%s' "$ip" >"$SHARE_IP"
    printf '%s' "$token" >"$SHARE_TOKEN"
    # The library's folder goes to the server as MUSIC_DIR when it is there,
    # and the one page then carries the 音乐 tab beside the recordings
    # (docs/research/music.md section 5); without it the recordings are
    # served alone, as before.
    music_dir="$MUSIC_LIB"
    [ -d "$music_dir" ] || music_dir=""
    ( trap '' HUP
      MUSIC_DIR="$music_dir" \
      exec "$SHAREHTTPD" "$ip" "$SHARE_PORT" "$token" "$REC_DIR" "$SHARE_PAGE" "$SHARE_IDLE" ) \
        >/dev/null 2>&1 </dev/null &
    printf '%s\n' "$!" >"$SHARE_PID"
    # Up to five seconds of the clock, not a count of looks: on a busy pen each
    # look costs four processes, and a count runs out before the server is up.
    waited=$(now)
    while [ "$(( $(now) - waited ))" -lt 5 ] && ! sharing; do
        sleep 0.05
    done
    sharing || return 2
}

share_json() {   # the share object of rec-state
    if sharing; then
        printf '{"on":true,"url":"http://%s/%s/"}' "$(cat "$SHARE_IP" 2>/dev/null)" "$(cat "$SHARE_TOKEN" 2>/dev/null)"
    elif [ -n "$(wlan_ip)" ]; then
        printf '{"on":false}'
    else
        printf '{"on":false,"error":"no_wifi"}'
    fi
}

kind="${1:-}"
case "$kind" in
    rec-memo-state|rec-memo-sync-start)
        exec "$UNIFIED/memo_once.sh" "${kind#rec-memo-}"
        ;;
esac
mkdir -p "$WORK" 2>/dev/null
# A redirection that fails on a special builtin ends an ash script silently, so
# a recordings directory that cannot be made is answered, not run into.
mkdir -p "$REC_DIR" 2>/dev/null
[ -d "$REC_DIR" ] || answer '{"ok":false,"error":"no_disk"}'
# A boot that did not mount /mnt/sdcard leaves that path a folder of the root
# filesystem, where 227 MB is free and nothing written is seen again once it is
# mounted: a recording never goes there. The same stands in memo_once.sh.
on_root_fs && answer '{"ok":false,"error":"no_disk"}'
[ -f "$INDEX" ] || { : >>"$INDEX" 2>/dev/null || answer '{"ok":false,"error":"no_disk"}'; }

# One that ended without rec-stop is filed from what the pen still holds of it;
# after a reboot nothing is held, and the file speaks for itself.
if ! recording; then
    if [ -s "$IDFILE" ]; then
        if file_recording "$(cat "$IDFILE")" "$(cat "$STARTFILE" 2>/dev/null)"; then
            FILED_ID=$(cat "$IDFILE")   # it ended a moment ago by itself: rec-stop says it is kept
            FILED_DUR=$DUR
            FILED_BYTES=$BYTES
        fi
    fi
    rm -f "$PIDFILE" "$IDFILE" "$STARTFILE"
    adopt
fi

case "$kind" in
    rec-start)
        recording && answer '{"ok":false,"error":"recording"}'
        [ "$(free_kb)" -ge "$FREE_MIN" ] || answer '{"ok":false,"error":"low_space"}'
        set -- $("$DATE" '+%Y%m%dT%H%M%S %s')
        while [ -e "$REC_DIR/$1.mp3" ]; do     # an id is a second, and is only used once
            sleep 1
            set -- $("$DATE" '+%Y%m%dT%H%M%S %s')
        done
        rm -f "$PIDFILE" "$IDFILE" "$STARTFILE"
        # Both ends of the pipeline ignore the hangup: under adb the shell that
        # started them is hung up when its call ends, and took the recording with it.
        sh -c 'trap "" HUP; echo $$ >"$1"; shift; exec "$@"' sh "$PIDFILE" "$ARECORD" \
            -q -D default -f S16_LE -r 16000 -c 1 -t raw </dev/null 2>/dev/null \
          | sh -c 'trap "" HUP; exec "$@"' sh "$LAME" \
              -r -s 16 -m m -b 32 -S -t - "$REC_DIR/$1.mp3" >/dev/null 2>&1 &
        lame_pid=$!
        waited=$(now)
        while [ "$(( $(now) - waited ))" -lt 2 ] \
              && ! is_ours "$(head -n 1 "$PIDFILE" 2>/dev/null)" "$ARECORD_NAME"; do
            sleep 0.02
        done
        arecord_pid=$(head -n 1 "$PIDFILE" 2>/dev/null)
        printf '%s\n%s\n' "${arecord_pid:-}" "$lame_pid" >"$PIDFILE"
        # Only now is the recording known to every caller, by its arecord. Were
        # its id and its start written first, another caller in the time it takes
        # to exec would have seen no recording and tidied them away.
        printf '%s' "$2" >"$STARTFILE"
        printf '%s' "$1" >"$IDFILE"
        # The room left is watched while it records. Under FREE_MIN the recording
        # ends the way a stop ends it, and the next call files it.
        ( trap '' HUP
          while is_ours "${arecord_pid:-}" "$ARECORD_NAME"; do
              [ "$(free_kb)" -ge "$FREE_MIN" ] || { kill "${arecord_pid:-}" 2>/dev/null; break; }
              sleep "$SPACE_WATCH"
          done ) >/dev/null 2>&1 </dev/null &
        # arecord that cannot have the microphone, because a chat or a memo is
        # recording, exits at once. That is said, not covered by an ok.
        sleep "$SETTLE"
        recording || {
            is_ours "$lame_pid" "$LAME_NAME" && kill "$lame_pid" 2>/dev/null
            rm -f "$PIDFILE" "$IDFILE" "$STARTFILE" "$REC_DIR/$1.mp3"
            answer '{"ok":false,"error":"no_mic"}'
        }
        answer "{\"ok\":true,\"id\":\"$1\",\"rec\":true}"
        ;;
    rec-stop)
        recording || stopped_by_itself
        set -- $(cat "$PIDFILE")
        is_ours "${1:-}" "$ARECORD_NAME" && kill "${1:-}" 2>/dev/null
        i=0
        while is_ours "${2:-}" "$LAME_NAME" && [ "$i" -lt 30 ]; do
            sleep 0.1
            i=$((i + 1))
        done
        is_ours "${2:-}" "$LAME_NAME" && kill -9 "${2:-}" 2>/dev/null
        id=$(cat "$IDFILE")
        if file_recording "$id" "$(cat "$STARTFILE" 2>/dev/null)"; then
            rm -f "$PIDFILE" "$IDFILE" "$STARTFILE"
            answer "{\"ok\":true,\"id\":\"$id\",\"dur\":$DUR,\"bytes\":$BYTES}"
        fi
        rm -f "$PIDFILE" "$IDFILE" "$STARTFILE"
        answer '{"ok":false,"error":"not_recording"}'
        ;;
    rec-state)
        rec=false
        sec=0
        if recording; then
            rec=true
            start=$(cat "$STARTFILE" 2>/dev/null)
            [ -n "$start" ] || start=$(now)
            sec=$(( $(now) - start ))
        fi
        set -- $(filed)
        printf '{"ok":true,"rec":%s,"sec":%s,"count":%s,"bytes":%s,"free":%s,"share":%s}\n' \
            "$rec" "$sec" "${1:-0}" "${2:-0}" "$(( $(free_kb) * 1024 ))" "$(share_json)"
        ;;
    rec-list)
        set -- $(filed)
        # The table is oldest first: the newest LIST_MAX lines, turned around.
        rows=$(awk -F'\t' -v good="$GOOD" '$0 ~ good' "$INDEX" | tail -n "$LIST_MAX" \
            | awk '{ a[NR] = $0 } END { for (i = NR; i > 0; i--) print a[i] }' \
            | awk -F'\t' 'BEGIN { sep = "" }
                         { printf "%s{\"id\":\"%s\",\"t\":%s,\"dur\":%s,\"bytes\":%s}", sep, $1, $3, $4, $5
                           sep = "," }')
        printf '{"ok":true,"count":%s,"total_bytes":%s,"free":%s,"recordings":[%s]}\n' \
            "${1:-0}" "${2:-0}" "$(( $(free_kb) * 1024 ))" "$rows"
        ;;
    rec-delete)
        id="${2:-$(cat "$WORK/rec-delete.in" 2>/dev/null)}"
        # What the two servers that read the table take for an id. A memo is
        # filed here too, under memo-<time> (memo_once.sh); this verb is how the
        # computer's bridge deletes, so it takes a memo as it takes a recording.
        case "$id" in ''|*[!A-Za-z0-9_-]*) answer '{"ok":false,"error":"unknown_id"}' ;; esac
        # The one that runs has no line yet; it is known by its id alone.
        if recording && [ "$(cat "$IDFILE" 2>/dev/null)" = "$id" ]; then
            answer '{"ok":false,"error":"recording"}'
        fi
        if ! (
            "$FLOCK" -x 9 || exit 1
            awk -F'\t' -v id="$id" '$1 == id { found = 1 } END { exit !found }' "$INDEX" || exit 2
            awk -F'\t' -v id="$id" '$1 != id' "$INDEX" >"$INDEX.$$" &&
                mv -f "$INDEX.$$" "$INDEX" || { rm -f "$INDEX.$$"; exit 1; }
            rm -f "$REC_DIR/$id.mp3" "$MEMO_DIR/heard/$id"
        ) 9>>"$REC_DIR/index.lock"; then
            # If the row is still there, saving the new index failed.
            awk -F'\t' -v id="$id" '$1 == id { found = 1 } END { exit !found }' "$INDEX" &&
                answer '{"ok":false,"error":"cannot_write"}'
            answer '{"ok":false,"error":"unknown_id"}'
        fi
        answer '{"ok":true}'
        ;;
    rec-share-on)
        share_on
        rc=$?
        [ "$rc" -eq 0 ] || share_off
        case "$rc" in
            0) answer "{\"ok\":true,\"share\":$(share_json)}" ;;
            1) answer '{"ok":false,"error":"no_wifi","share":{"on":false,"error":"no_wifi"}}' ;;
            *) answer '{"ok":false,"error":"no_server","share":{"on":false,"error":"no_server"}}' ;;
        esac
        ;;
    rec-share-off)
        share_off
        answer "{\"ok\":true,\"share\":$(share_json)}"
        ;;
    *)
        answer '{"ok":false,"error":"unknown_verb"}'
        ;;
esac
