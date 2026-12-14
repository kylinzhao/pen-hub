#!/bin/sh
# radio_hls.sh <playlist-url> [work-directory] — the radio's HLS feeder,
# busybox sh and curl only.
#
# Writes the segments of a live HLS playlist to stdout, in order, for
# `gst-launch-1.0 fdsrc` to decode. A master playlist is followed one level
# down. It copes with CRLF playlists, text after the EXTINF comma
# ("7.01, no desc"), relative, absolute and protocol-relative segment
# addresses, tokens in addresses (kept; a segment is "seen" by its file name
# without the query) and an #EXT-X-MAP init segment, which goes out first.
# The segments of one poll go through one curl, so one TLS handshake serves
# them all: a station with one-second segments costs two handshakes a poll,
# not one a segment. A segment is written whole or not at all: one that
# broke off half way is dropped, and the decoder never sees its cut end.
#
#   RADIO_LEAD    seconds of the window to start from, counted back from the
#                 newest segment and at least three segments (default 20; 0
#                 starts at the oldest)
#   POLL          seconds between two polls of the playlist (default 2)
#   IDLE_ROUNDS   polls without a downloaded segment before exit 3 (default
#                 TARGETDURATION / POLL + 3)
#   RADIO_SECONDS stop, between two segments, once this many seconds passed
#                 (default 0: never; for probes and tests)
#   WORK          where it keeps its files, as the second argument or in the
#                 environment (default /tmp/vibewand-pen-cmd)
#
# Exit 3 when the playlist stopped moving, 4 when the address stopped
# answering a playlist: radio_watch.sh reconnects on both. A segment that
# fails to download is skipped, not retried: a hole beats a stall.
#
# One curl runs at a time and its pid is in $WORK/radio-curl.pid, so the
# radio can pause or stop the feeder, its curl and the player as a whole.
# The player pulls at the pace of the sound, so the feeder runs ahead only
# by what the playlist's window holds.
set -u

URL="${1:?usage: radio_hls.sh <playlist-url> [work-directory]}"
WORK="${2:-${WORK:-/tmp/vibewand-pen-cmd}}"
POLL="${POLL:-2}"
LEAD="${RADIO_LEAD:-20}"
case "$POLL" in ''|*[!0-9]*) POLL=2 ;; esac
case "$LEAD" in ''|*[!0-9]*) LEAD=20 ;; esac
[ "$POLL" -ge 1 ] || POLL=1
mkdir -p "$WORK" 2>/dev/null || WORK="${TMPDIR:-/tmp}/radio-hls.$$"
mkdir -p "$WORK" 2>/dev/null || exit 2

seen="$WORK/radio-seen"
skipped="$WORK/radio-seen.skip"
plist="$WORK/radio-playlist.tmp"
queue="$WORK/radio-queue.tmp"
curl_pid="$WORK/radio-curl.pid"
: >"$seen"
stop_at=0
case "${RADIO_SECONDS:-0}" in
    ''|*[!0-9]*|0) ;;
    *) stop_at=$(( $(date +%s) + RADIO_SECONDS )) ;;
esac

# A command in a shell of its own that first writes its pid to the file
# named first, then becomes the command: the pid on record is the program's.
R_PID='echo $$ >"$1"; shift; exec "$@"'

r_curl() { # r_curl <curl options and addresses>: one curl, its pid on record
    sh -c "$R_PID" sh "$curl_pid" curl -4 -sS -f -L "$@" 2>/dev/null
}

fetch_playlist() { # <address>: the body in $plist, the address it came from on stdout
    r_curl -m 12 --speed-limit 2000 --speed-time 10 -o "$plist" -w '%{url_effective}' "$1"
}

segment_whole() { # <n> <curl's exit code>: was segment n of this poll downloaded whole?
    grep -q '^HTTP/[^ ]* 200' "$WORK/radio-head.$1" 2>/dev/null && [ -s "$WORK/radio-seg.$1" ] || return 1
    [ "$2" -eq 0 ] && return 0
    len=$(sed -n 's/^[Cc]ontent-[Ll]ength: *\([0-9]*\).*/\1/p' "$WORK/radio-head.$1" | tail -1)
    [ -z "$len" ] || [ "$len" -eq "$(wc -c <"$WORK/radio-seg.$1" | tr -d ' ')" ]
}

join() { # join <base address> <playlist line>: the line's absolute address
    case "$2" in
        http://*|https://*) printf '%s' "$2" ;;
        //*) printf '%s%s' "${1%%:*}:" "$2" ;;
        /*) h="${1#*://}"; printf '%s//%s%s' "${1%%:*}:" "${h%%/*}" "$2" ;;
        *) b="${1%%\?*}"; printf '%s/%s' "${b%/*}" "$2" ;;
    esac
}

# The first line that is not a tag: the address of the master's first variant.
AWK_FIRST='/^[^#]/ { print; exit }'

# A playlist on stdin, CR stripped: "duration<TAB>address" a segment, oldest
# first. A segment with no EXTINF before it gets 0; the #EXT-X-MAP gets -1.
AWK_LIST='
/^#EXT-X-MAP:/ {
    if (match($0, /URI="[^"]*"/)) print "-1\t" substr($0, RSTART + 5, RLENGTH - 6)
    next
}
/^#EXTINF:/ {
    d = $0; sub(/^#EXTINF:/, "", d); sub(/,.*/, "", d); dur = d + 0
    next
}
/^#/ { next }
{
    u = $0; gsub(/[ \t]+$/, "", u)
    if (u != "") print dur "\t" u
    dur = 0
}'

# The lines whose segment was not seen yet. With keep > 0 (the first playlist
# only) the segments before the last keep are passed over, and their names go
# to the skip file so they are never fetched: the radio starts near the live
# edge instead of at the back of the window.
AWK_NEW='
BEGIN { while ((getline l < seen) > 0) have[l] = 1 }
{
    dur[NR] = $1; url[NR] = $2
    key[NR] = $2; sub(/\?.*/, "", key[NR]); n = split(key[NR], part, "/"); key[NR] = part[n]
    if (dur[NR] >= 0) ns++
}
END {
    from = (keep > 0 && ns > keep) ? ns - keep + 1 : 1
    for (i = 1; i <= NR; i++) {
        if (key[i] in have) continue
        if (dur[i] >= 0 && ++k < from) { print key[i] > skip; continue }
        print dur[i] "\t" url[i]
    }
}'

base="$URL"
idle_max="${IDLE_ROUNDS:-0}"
case "$idle_max" in ''|*[!0-9]*) idle_max=0 ;; esac
keep=0
idle=0 bad=0 hops=0 first=1
while :; do
    if ! eff=$(fetch_playlist "$base") || ! grep -q '#EXTM3U' "$plist"; then
        bad=$((bad + 1))
        [ "$bad" -lt 5 ] || exit 4
        sleep "$POLL"
        continue
    fi
    bad=0
    [ -n "$eff" ] && base="$eff"
    if grep -q '^#EXT-X-STREAM-INF' "$plist"; then
        hops=$((hops + 1))
        [ "$hops" -le 4 ] || exit 4
        mu=$(awk "$AWK_FIRST" "$plist")
        [ -n "$mu" ] || { sleep "$POLL"; continue; }
        base=$(join "$base" "$mu")
        continue
    fi
    hops=0
    if [ "$first" -eq 1 ]; then
        first=0
        td=$(sed -n 's/^#EXT-X-TARGETDURATION:\([0-9]*\).*/\1/p' "$plist" | head -1)
        case "$td" in ''|*[!0-9]*|0) td=10 ;; esac
        [ "$idle_max" -gt 0 ] || idle_max=$((td / POLL + 3))
        if [ "$LEAD" -gt 0 ]; then
            keep=$((LEAD / td + 1))
            [ "$keep" -ge 3 ] || keep=3
        fi
    fi
    rm -f "$skipped"
    tr -d '\r' <"$plist" | awk "$AWK_LIST" | awk -v seen="$seen" -v skip="$skipped" -v keep="$keep" "$AWK_NEW" >"$queue"
    keep=0
    [ -f "$skipped" ] && cat "$skipped" >>"$seen"
    # One curl fetches the segments of this poll, each into a file of its own
    # with its response headers beside it (one --next group a segment).
    set --
    n=0
    while read -r _ u; do
        [ -n "$u" ] || continue
        key="${u%%\?*}"
        printf '%s\n' "${key##*/}" >>"$seen"
        n=$((n + 1))
        set -- "$@" --next -4 -sS -f -L -m 20 --speed-limit 2000 --speed-time 15 \
            -o "$WORK/radio-seg.$n" -D "$WORK/radio-head.$n" "$(join "$base" "$u")"
    done <"$queue"
    tail -n 64 "$seen" >"$seen.2" 2>/dev/null && mv -f "$seen.2" "$seen"
    got=0
    if [ "$n" -gt 0 ]; then
        shift
        r_curl "$@"
        rc=$?
        i=0
        while [ "$i" -lt "$n" ]; do
            i=$((i + 1))
            if segment_whole "$i" "$rc"; then
                cat "$WORK/radio-seg.$i"
                got=$((got + 1))
            fi
            rm -f "$WORK/radio-seg.$i" "$WORK/radio-head.$i"
        done
    fi
    if [ "$got" -gt 0 ]; then idle=0; else idle=$((idle + 1)); fi
    [ "$idle" -lt "$idle_max" ] || exit 3
    if [ "$stop_at" -gt 0 ] && [ "$(date +%s)" -ge "$stop_at" ]; then exit 0; fi
    sleep "$POLL"
done
