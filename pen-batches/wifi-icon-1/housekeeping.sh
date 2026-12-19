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
#  - net.json is written in the background: whether Wi-Fi holds an address and
#    whether the home hub answers healthz. The home's Wi-Fi mark reads it (the
#    factory's own signals stay empty at boot, 2026-12-19).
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

# net.json for the home's Wi-Fi mark: wifi = wlan0 holds an address, hub = the
# hub URL from config.json answers healthz, the same check the voice path makes
# before it speaks to the hub. Written in the background (a curl away from home
# waits up to two seconds) and moved into place at once, so the home never reads
# half a file. The hook serves it at 127.0.0.1:18791/state/net.
(
    wifi_up=0
    ifconfig wlan0 2>/dev/null | grep -q "inet addr" && wifi_up=1
    hub_up=0
    hub_url=$(sed -n "s/.*\"api_url\": *\"\([^\"]*\)\".*/\1/p" "$VW_DIR/config.json" 2>/dev/null | head -1)
    if [ -n "$hub_url" ] && [ "$(curl -4 -s --connect-timeout 1 -m 2 -o /dev/null -w '%{http_code}' "$hub_url/healthz" 2>/dev/null)" = "200" ]; then
        hub_up=1
    fi
    mkdir -p /tmp/vibewand-pen-cmd 2>/dev/null
    printf '{"wifi":%s,"hub":%s}\n' "$wifi_up" "$hub_up" >/tmp/vibewand-pen-cmd/net.json.new 2>/dev/null &&
        mv -f /tmp/vibewand-pen-cmd/net.json.new /tmp/vibewand-pen-cmd/net.json
) >/dev/null 2>&1 </dev/null &
exit 0
