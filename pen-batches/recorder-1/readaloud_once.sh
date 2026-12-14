#!/bin/sh
# readaloud_once.sh list | read — the texts pushed through the hub's POST
# /api/speak (the owner's 推送朗读 page), for the pen's own 朗读 page.
#
#   list   {"ok":true,"items":[{"id","text"}]}, newest first, at most 8, each
#          text cut to what a row can show; offline when the hub is out of reach.
#   read   speaks the entry whose id is in /tmp/vibewand-pen-cmd/readaloud-read.in,
#          whole, sentence by sentence.
set -u

VW_DIR=/userdata/vibewand
UNIFIED="$(cd "$(dirname "$0")" && pwd)"
WORK=/tmp/vibewand-pen-cmd
mkdir -p "$WORK" 2>/dev/null

cfg() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "$VW_DIR/config.json" 2>/dev/null | head -1; }
URL=$(cfg api_url)
TOKEN=$(cfg api_token)

offline_list='{"ok":false,"items":[],"error":"offline"}'

if [ -z "$URL" ] || [ -z "$TOKEN" ]; then
    case "${1:-list}" in
        list) printf '%s\n' "$offline_list" ;;
        *) printf '{"ok":false,"error":"offline"}\n' ;;
    esac
    exit 0
fi

rm -f "$WORK/readaloud.json"
code=$(curl -4 -s --connect-timeout 3 -m 8 -o "$WORK/readaloud.json" -w '%{http_code}' \
  -H "Authorization: Bearer $TOKEN" "$URL/api/readaloud" 2>/dev/null)
if [ "$code" != "200" ] || [ ! -s "$WORK/readaloud.json" ]; then
    rm -f "$WORK/readaloud.json"
    case "${1:-list}" in
        list) printf '%s\n' "$offline_list" ;;
        *) printf '{"ok":false,"error":"offline"}\n' ;;
    esac
    exit 0
fi

case "${1:-list}" in
    list)
        sqlite3 :memory: "select json_object('ok', json('true'), 'items', coalesce(json_group_array(json_object('id', json_extract(value, '\$.id'), 'text', replace(substr(coalesce(json_extract(value, '\$.text'), ''), 1, 120), char(10), ' '))), json('[]')), 'error', '') from (select value from json_each(cast(readfile('$WORK/readaloud.json') as text), '\$.readaloud') limit 8)"
        ;;
    read)
        id=$(cat "$WORK/readaloud-read.in" 2>/dev/null)
        esc_id=$(printf '%s' "$id" | sed "s/'/''/g")
        text=$(sqlite3 :memory: "select coalesce(json_extract(value, '\$.text'), '') from json_each(cast(readfile('$WORK/readaloud.json') as text), '\$.readaloud') where json_extract(value, '\$.id') = '$esc_id' limit 1" 2>/dev/null)
        if [ -n "$text" ]; then
            killall -q aplay 2>/dev/null || true
            for p in $(ps -ef | awk '$9 == "--tts-test" || $10 ~ /speak_once[.]sh$/ {print $2}'); do
                kill "$p" 2>/dev/null || true
            done
            "$UNIFIED/speak_once.sh" "$text" >/dev/null 2>&1 </dev/null &
            printf '{"ok":true}\n'
        else
            printf '{"ok":false,"error":"no_such_item"}\n'
        fi
        ;;
esac
rm -f "$WORK/readaloud.json"
