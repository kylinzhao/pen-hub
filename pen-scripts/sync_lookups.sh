#!/bin/sh
# sync_lookups.sh — ship the factory app's lookup history to the hub.
#
# The factory app keeps every lookup in /userdata/databases/dictpen-DATA.db,
# table history_table (id, display, description, createTime). Its 生词本
# (words_table) fills only when a word is saved by hand, so the hub builds the
# word book out of the history instead. The query runs on a copy of the
# database, so no SQLite connection is ever made to the app's own file.
#
# Idempotent: rows carry the pen's own ids and the hub drops the ones it has.
# The last id accepted is kept in lookup_sync.cursor and moves only after the
# hub took the batch. api_url and api_token come from config.json.
#
# Nothing here is an error. There is nothing to do, or nothing can be done, and
# the next minute tries again.
set -u

VW_DIR=/userdata/vibewand
DB=/userdata/databases/dictpen-DATA.db
CURSOR="$VW_DIR/lookup_sync.cursor"
WORK=/tmp/vibewand-sync
BATCH=50

log() { echo "[$(date '+%F %T')] $*"; }
cfg() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "$VW_DIR/config.json" | head -1; }

URL=$(cfg api_url)
TOKEN=$(cfg api_token)
[ -n "$URL" ] && [ -n "$TOKEN" ] || exit 0
[ -f "$DB" ] || exit 0
mkdir -p "$WORK" 2>/dev/null || exit 0

# One run at a time. The flag holds a pid, so a run that was killed does not
# stop the next one.
old=$(cat "$WORK/busy" 2>/dev/null)
[ -n "$old" ] && kill -0 "$old" 2>/dev/null && exit 0
echo $$ > "$WORK/busy"
trap 'rm -f "$WORK/busy"' EXIT

# The journal goes with the copy, so SQLite can roll back a write that was in
# progress. A copy that fails its check is left alone until the next minute.
rm -f "$WORK/db.copy-journal"
[ -f "$DB-journal" ] && cp "$DB-journal" "$WORK/db.copy-journal" 2>/dev/null
cp "$DB" "$WORK/db.copy" 2>/dev/null || exit 0
[ "$(sqlite3 "$WORK/db.copy" 'pragma integrity_check' 2>/dev/null)" = "ok" ] || exit 0
while :; do
    last=$(cat "$CURSOR" 2>/dev/null)
    case "$last" in ''|*[!0-9]*) last=0 ;; esac
    # A new database file numbers its rows from 1 again, below the last id the hub took.
    top=$(sqlite3 "$WORK/db.copy" "select coalesce(max(id), 0) from history_table")
    [ "$top" -lt "$last" ] && last=0
    sqlite3 "$WORK/db.copy" >"$WORK/body.json" "select json_object('lookups', json_group_array(json_object('pen_id', id, 'at', createTime, 'display', display, 'result', case when json_valid(description) then json(description) else null end))) from history_table where id > $last order by id limit $BATCH" || exit 0
    [ "$(wc -c <"$WORK/body.json" | tr -d ' ')" -gt 16 ] || exit 0
    newest=$(sqlite3 "$WORK/db.copy" "select max(id) from (select id from history_table where id > $last order by id limit $BATCH)")
    code=$(curl -4 -s -m 20 -o "$WORK/reply" -w '%{http_code}' -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' --data-binary @"$WORK/body.json" "$URL/api/pen/lookups")
    if [ "$code" = "200" ]; then
        echo "$newest" >"$CURSOR"
        log "sent lookups $((last + 1)) to $newest: $(head -c 100 "$WORK/reply")"
    else
        log "lookups after $last not sent: http $code $(head -c 100 "$WORK/reply")"
        exit 0
    fi
done
