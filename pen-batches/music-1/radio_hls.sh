#!/bin/sh
# radio_hls.sh <playlist-url> — the pen's HLS feeder, busybox sh + curl only.
# Polls a live HLS playlist, downloads segments in order, writes the byte
# stream to stdout (pipe it into gst-launch-1.0 fdsrc). Handles:
#   - master playlists (#EXT-X-STREAM-INF) followed one level down
#   - relative, absolute and protocol-relative (//host) segment URLs
#   - CRLF playlists, and EXTINF lines with text after the comma ("7.01, no desc")
#   - tokened segment lines (query strings kept as-is)
# Backpressure: the downstream gst pipeline pulls at realtime, so curl blocks
# when the pipe is full; the feeder never runs far ahead by itself.
# Failure policy: if the playlist does not advance for SKIP_ROUNDS polls, exit
# 3 so the supervisor can reconnect. If a segment download fails, skip it once
# and continue (a 2-10 s hole beats a stall).
set -u

URL="${1:?usage: radio_hls.sh <playlist-url>}"
POLL="${POLL:-2}"            # seconds between playlist polls
SKIP_ROUNDS="${SKIP_ROUNDS:-6}"   # polls without a new segment before giving up
# awk program: read a playlist on stdin, print "duration<TAB>url" per segment.
AWK_PL='
/^#EXT-X-STREAM-INF/ { master=1; next }
/^#EXTINF:/ {
    line=$0; sub(/^#EXTINF:/, "", line)
    sub(/,.*/, "", line)            # drop ", no desc" style suffixes
    d=line; getline u               # next line is the segment URL
    gsub(/\r/, "", u)
    if (u != "") print d "\t" u
    next
}
/^#/ { next }
{
    u=$0; gsub(/\r/, "", u)
    if (u != "") print "0\t" u      # media playlist tail without EXTINF
}
'
# awk program: read the master playlist, print its first variant URL.
AWK_MASTER='/^[^#]/ { u=$0; gsub(/\r/, "", u); if (u != "") { print u; exit } }'

join() { # join <base-url> <line> -> absolute url, query kept
    case "$2" in
        http://*|https://*) printf '%s' "$2" ;;
        //*) printf '%s%s' "$(printf '%s' "$1" | cut -d/ -f1)" "$2" ;;
        /*) printf '%s//%s%s' "$(printf '%s' "$1" | cut -d/ -f1)" \
                "$(printf '%s' "$1" | cut -d/ -f3)" "$2" ;;
        *)  # relative: strip the query from the base, then its last path part
            b=$(printf '%s' "$1" | sed 's/?.*//'); b=${b%/*}
            printf '%s/%s' "$b" "$2" ;;
    esac
}

fetch() { # fetch <url> -> body on stdout, non-empty
    curl -4 -sS -m 12 --speed-limit 2000 --speed-time 10 "$1" 2>/dev/null
}

# main loop
base="$URL"
seen="/tmp/vibewand-pen-cmd/radio.segments"   # last 64 segment keys, one per line
: >"$seen" 2>/dev/null || seen=/tmp/radio.segments
rounds_idle=0
while :; do
    pl=$(fetch "$base") || pl=""
    case "$pl" in *#EXTM3U*) ;; *) sleep 2; continue ;; esac
    if printf '%s\n' "$pl" | grep -q '^#EXT-X-STREAM-INF' 2>/dev/null; then
        mu=$(printf '%s\n' "$pl" | awk "$AWK_MASTER" | head -1)
        [ -n "$mu" ] || { sleep "$POLL"; continue; }
        base=$(join "$URL" "$mu")
        continue
    fi
    # enqueue: newest last; walk the list, download segments we have not seen
    advanced=0
    printf '%s\n' "$pl" | tr -d '\r' | awk "$AWK_PL" | while IFS="$(printf '\t')" read -r d u; do
        [ -n "$u" ] || continue
        key=$(printf '%s' "$u" | sed 's/?.*//' | awk -F/ '{print $NF}')
        grep -qxF "$key" "$seen" 2>/dev/null && continue
        # remember (bounded)
        printf '%s\n' "$key" >>"$seen"
        tail -64 "$seen" >"$seen.2" 2>/dev/null && mv "$seen.2" "$seen"
        su=$(join "$base" "$u")
        curl -4 -sS -m 20 --speed-limit 2000 --speed-time 15 "$su" 2>/dev/null
    done
    # the while ran in a subshell: detect progress by size growth of $seen
    # (the parent re-reads it next round); idle counting by playlist seq:
    seq=$(printf '%s\n' "$pl" | sed -n 's/^#EXT-X-MEDIA-SEQUENCE://p' | tr -d '\r')
    if [ -n "$seq" ] && [ "$seq" = "${seq_last:-}" ]; then
        rounds_idle=$((rounds_idle + 1))
    else
        rounds_idle=0
        seq_last="$seq"
    fi
    if [ "$rounds_idle" -ge "$SKIP_ROUNDS" ]; then
        exit 3   # playlist stopped advancing: let the supervisor reconnect
    fi
    sleep "$POLL"
done
