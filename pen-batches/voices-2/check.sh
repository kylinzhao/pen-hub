# Runs on the pen with $b holding the staged files in RAM.
o=$(tr -cd '{' <"$b/VoicesPage.qml" | wc -l); c=$(tr -cd '}' <"$b/VoicesPage.qml" | wc -l)
[ "$o" = "$c" ] || { echo "VoicesPage.qml: $o braces open, $c close"; exit 1; }
[ "$(sqlite3 :memory: "select json_valid(cast(readfile('$b/voices.json') as text))")" = 1 ] || { echo "voices.json is not JSON"; exit 1; }
grep -q 'readonly property int perPage: 4' "$b/VoicesPage.qml" || { echo "the page is not four on a page"; exit 1; }
grep -q '温柔妈妈' "$b/voices.json" && { echo "a voice is still named as a person"; exit 1; }
for f in SettingsVoiceRow.qml voices_once.sh speak_once.sh pen_cmd.sh; do
  [ -s "/userdata/vibewand/unified/$f" ] || { echo "MISSING $f on flash: apply voices-1 first"; exit 1; }
done
echo "staged: $(ls "$b" | tr '\n' ' ')"
echo "the page as it is on flash now: $(grep -c 'GridView' /userdata/vibewand/unified/VoicesPage.qml 2>/dev/null) grids, $(wc -c </userdata/vibewand/unified/VoicesPage.qml 2>/dev/null | tr -d ' ') bytes"
echo "voices named: $(sqlite3 :memory: "select group_concat(json_extract(value, '\$.name'), ' ') from json_each(cast(readfile('$b/voices.json') as text), '\$.voices')")"
