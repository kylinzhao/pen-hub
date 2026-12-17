#!/bin/sh
# housekeeping.sh — what the wrapper needs done again and again on the pen.
#
# Both supervise loops of the wrapper call it about three times a second; it
# does its work at most once a minute and never for long.
#
#  - Logs are kept small. The factory app writes about 20 KB of log a minute
#    and /userdata has half a gigabyte, so a log over two megabytes is cut
#    down to its last 256 KB. The copy is written back into the same file, so
#    the app keeps writing to it.
#  - sync_lookups.sh is started in the background.
#  - dict_once.sh's sync is started in the background too (听写: the marks
#    and the words, docs/research/dictation.md, section 9).
set -u

LOG_DIR=/userdata/vibewand/logs
VW_DIR=/userdata/vibewand
STAMP=/tmp/vibewand_housekeeping
LIMIT=2097152
KEEP=262144

now=$(date +%s)
last=$(cat "$STAMP" 2>/dev/null)
case "$last" in ''|*[!0-9]*) last=0 ;; esac
[ $((now - last)) -ge 60 ] || exit 0
echo "$now" >"$STAMP"

for f in "$LOG_DIR"/*.log; do
    [ -f "$f" ] || continue
    size=$(wc -c <"$f" | tr -d ' ')
    [ "$size" -gt "$LIMIT" ] || continue
    if tail -c "$KEEP" "$f" >"$f.tail" 2>/dev/null; then
        cat "$f.tail" >"$f"
        rm -f "$f.tail"
    fi
done

[ -x "$VW_DIR/sync_lookups.sh" ] && "$VW_DIR/sync_lookups.sh" >"$LOG_DIR/sync_lookups.log" 2>&1 &
[ -x "$VW_DIR/unified/dict_once.sh" ] && "$VW_DIR/unified/dict_once.sh" dict-sync >/dev/null 2>&1 &
exit 0
