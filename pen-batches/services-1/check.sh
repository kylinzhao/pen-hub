# Runs on the pen with $b holding the staged files in RAM.
for f in dicpen housekeeping.sh sync_lookups.sh capture_helper.sh; do sh -n "$b/$f" && echo "syntax ok: $f"; done
echo "SQLite builds the sync JSON here: $(sqlite3 :memory: "select json_object('lookups', json_group_array(json_object('pen_id', 1, 'at', 'x', 'display', 'y', 'result', null)))")"
grep -c "housekeeping.sh" "$b/dicpen" | sed 's/^/the wrapper calls housekeeping.sh this many times: /'
