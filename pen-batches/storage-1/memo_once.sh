#!/bin/sh
# memo_once.sh <keep|sync-start|sync|state> — 语音速记's own side of the pen: the sound of
# each memo is kept on the pen the way the recorder keeps a recording, and the
# home hub turns it into words when it can.
#
#   keep    files $WORK/voice.wav as a recording of its own, id memo-<time>, and
#           then sends it to the hub. At home the words come back at once; away
#           the memo waits on the pen. The answer is the hub's, with the id.
#   sync    sends what is kept and not yet heard. One that is heard, or that the
#           hub says holds no speech, is not sent again; one the hub could not be
#           asked is kept for the next time. Answers {"ok":true,"sent":n,"failed":n}.
#   state   how many are kept and waiting, and the share server of the recorder.
#
# The table of recordings is the recorder's, <REC_DIR>/index.tsv, five fields a
# line, and both servers that read it (sharehttpd on the pen, the bridge on the
# computer) skip a line with another number of fields. So a memo is known by its
# id alone, and whether the hub has heard it is tracked in $MEMO_DIR/heard/.
# The recordings live on /mnt/sdcard since batch storage-1 (2026-12-17), as
# recorder_once.sh's head says.
set -u

UNIFIED="${UNIFIED:-$(cd "$(dirname "$0")" && pwd)}"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
REC_DIR="${REC_DIR:-/mnt/sdcard/vibewand/recordings}"
MEMO_DIR="${MEMO_DIR:-/userdata/vibewand/memos}"
VW_DIR="${VW_DIR:-/userdata/vibewand}"
WAV="$WORK/voice.wav"
LAME="${LAME:-lame}"
DATE="${DATE:-date}"
DF="${DF:-df}"
CURL="${CURL:-curl}"
HEARD_DIR="$MEMO_DIR/heard"
REPLY="$WORK/memo-reply.$$.json"
FLOCK="${FLOCK:-flock}"
FRAME=144                      # bytes of one MP3 frame: less is no audio

cfg() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "$VW_DIR/config.json" 2>/dev/null | head -1; }
URL=$(cfg api_url)
TOKEN=$(cfg api_token)

speak_async() {
    [ -x "$UNIFIED/speak_once.sh" ] || return 0
    sh "$UNIFIED/stop_speech.sh"
    "$UNIFIED/speak_once.sh" "$1" >/dev/null 2>&1 </dev/null &
}

json_field() { # json_field <file> <path>; empty when the file is missing or not JSON
    [ -s "$1" ] || return 0
    esc=$(sed "s/'/''/g" "$1")
    sqlite3 :memory: "select coalesce(json_extract('$esc', '$2'), '')" 2>/dev/null
}

size_of() { wc -c 2>/dev/null <"$1" | tr -d ' '; }

# Whether $REC_DIR sits on the pen's root filesystem: the boot that did not
# mount /mnt/sdcard (recorder_once.sh's prologue says what it would cost). A
# memo is never filed there.
on_root_fs() { [ "$("$DF" -k "$REC_DIR" 2>/dev/null | awk 'NR == 2 { print $1 }')" = "/dev/root" ]; }

answer() { printf '%s\n' "$1"; exit 0; }

memo_ids() {
    awk -F'\t' 'NF == 5 && $1 ~ /^memo-[0-9]+T[0-9]+(-[a-f0-9]+)?$/ { print $1 }' "$REC_DIR/index.tsv" 2>/dev/null
}

waiting() {   # the memos the hub has not heard, oldest first
    for id in $(memo_ids); do
        [ -s "$REC_DIR/$id.mp3" ] && [ ! -e "$HEARD_DIR/$id" ] && printf '%s\n' "$id"
    done
    return 0
}

home() {   # whether the home hub answers
    [ -n "$URL" ] && [ -n "$TOKEN" ] \
        && [ "$("$CURL" -4 -s --connect-timeout 1 -m 2 -o /dev/null -w '%{http_code}' \
              "$URL/healthz" 2>/dev/null)" = "200" ]
}

send() {   # send <id>: 0 the hub has heard it (or says it holds no speech), 1 ask again
    mp3="$REC_DIR/$1.mp3"
    [ -s "$mp3" ] || return 1
    # The sound goes as WAV, the form the hub's ear takes: what lame kept is undone.
    # File to file: asked for stdout instead, lame 3.100 writes nothing.
    wav="$WORK/memo.$$.wav"
    rm -f "$wav"
    "$LAME" --decode "$mp3" "$wav" >/dev/null 2>&1 || { rm -f "$wav"; return 1; }
    rc=1
    if [ -s "$wav" ]; then
        : >"$REPLY"
        code=$("$CURL" -4 -s --connect-timeout 3 -m 35 \
          -o "$REPLY" -w '%{http_code}' \
          -H "Authorization: Bearer $TOKEN" \
          -H "Idempotency-Key: $1" \
          -H 'Content-Type: application/wav' \
          -H 'Expect:' \
          --data-binary @"$wav" \
          "$URL/api/pen/voice-memo" 2>/dev/null)
        rm -f "$wav"
        if [ "$code" = "200" ] && [ -s "$REPLY" ]; then
            ok=$(json_field "$REPLY" '$.ok')
            err=$(json_field "$REPLY" '$.error')
            # An answer is an answer: heard, or nothing in it to hear. Any other
            # error (the brain is down, the store would not take it) is tried again.
            case "$ok$err" in
                1) : >"$HEARD_DIR/$1" && rc=0 ;;
                0no_speech) : >"$HEARD_DIR/$1" && rc=2 ;;
            esac
        fi
    fi
    [ "$rc" -ne 1 ] || rm -f "$REPLY"   # heard: the reply is left for the caller to pass on
    return $rc
}

kind="${1:-}"
mkdir -p "$WORK" "$REC_DIR" "$MEMO_DIR" "$HEARD_DIR" 2>/dev/null
[ -d "$REC_DIR" ] && [ -d "$HEARD_DIR" ] || answer '{"ok":false,"error":"no_disk"}'
on_root_fs && answer '{"ok":false,"error":"no_disk"}'
INDEX="$REC_DIR/index.tsv"
trap 'rm -f "$REPLY"' EXIT

case "$kind" in
keep)
    # The sound is kept before anything is asked of the hub: a pen away from
    # home, or with the hub down, loses nothing.
    bytes=$(size_of "$WAV")
    [ -n "$bytes" ] && [ "$bytes" -ge 5200 ] || { rm -f "$WAV"; answer '{"ok":false,"text":"","error":"no_speech"}'; }
    stamp=$("$DATE" '+%Y%m%dT%H%M%S')
    epoch=$("$DATE" '+%s')
    suffix=$(od -An -N 8 -tx1 /dev/urandom | tr -d ' \n')
    [ "${#suffix}" -eq 16 ] || answer '{"ok":false,"error":"no_disk"}'
    id="memo-$stamp-$suffix"
    part="$REC_DIR/.$id.part"
    if ! "$LAME" -s 16 -m m -b 32 -S -t "$WAV" "$part" >/dev/null 2>&1; then
        rm -f "$part"
        answer '{"ok":false,"error":"no_disk"}'
    fi
    size=$(size_of "$part")
    if [ "${size:-0}" -lt "$FRAME" ] || ! (
        "$FLOCK" -x 9 || exit 1
        { [ ! -e "$INDEX" ] || cat "$INDEX"; } >"$INDEX.$$" &&
            printf '%s\t%s.mp3\t%s\t%s\t%s\n' "$id" "$id" "$epoch" "$((bytes / 32000))" "$size" >>"$INDEX.$$" &&
            mv -f "$part" "$REC_DIR/$id.mp3" && mv -f "$INDEX.$$" "$INDEX"
    ) 9>>"$REC_DIR/index.lock"; then
        rm -f "$part" "$INDEX.$$"
        answer '{"ok":false,"error":"no_disk"}'
    fi
    rm -f "$WAV"
    if home; then
        send "$id"
        case $? in
            0)
                text=$(json_field "$REPLY" '$.text')
                speak_async "记下了：$text"
                escaped=$(sed "s/'/''/g" "$REPLY")
                sqlite3 :memory: "select json_object('ok', json('true'), 'id', '$id', 'text', json_extract('$escaped', '$.text'))"
                exit 0 ;;
            2) printf '{"ok":false,"text":"","error":"no_speech","id":"%s"}\n' "$id"; exit 0 ;;
        esac
    fi
    printf '{"ok":false,"text":"","error":"offline","id":"%s"}\n' "$id"
    ;;
sync-start)
    ( trap '' HUP; exec "$0" sync ) >/dev/null 2>&1 </dev/null &
    answer '{"ok":true}'
    ;;
sync)
    (
        "$FLOCK" -n 8 || answer '{"ok":true,"sent":0,"failed":0}'
        sent=0
        failed=0
        pending=$(waiting)
        if [ -n "$pending" ]; then
            home || answer '{"ok":true,"sent":0,"failed":0,"away":true}'
            for id in $pending; do
                [ -e "$HEARD_DIR/$id" ] && continue
                send "$id"
                case $? in
                    0) sent=$((sent + 1)) ;;
                    1) failed=1; break ;;
                esac
            done
        fi
        printf '{"ok":true,"sent":%s,"failed":%s}\n' "$sent" "$failed"
    ) 8>>"$WORK/memo-sync.lock"
    ;;

state)
    set -- $(memo_ids | wc -l | tr -d ' ')
    waiting_n=$(waiting | wc -l | tr -d ' ')
    # The share server is the recorder's: whether it runs and at what address is
    # what its helper says, and is not worked out here a second time.
    share='{"on":false}'
    if [ -x "$UNIFIED/recorder_once.sh" ]; then
        share=$("$UNIFIED/recorder_once.sh" rec-state 2>/dev/null \
            | sed -n 's/.*"share":\({[^}]*}\).*/\1/p' | head -n 1)
        [ -n "$share" ] || share='{"on":false}'
    fi
    printf '{"ok":true,"count":%s,"waiting":%s,"share":%s}\n' "${1:-0}" "${waiting_n:-0}" "$share"
    ;;
*)
    answer '{"ok":false,"error":"unknown_verb"}'
    ;;
esac
