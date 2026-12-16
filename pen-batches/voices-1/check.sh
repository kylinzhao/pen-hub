# Runs on the pen with $b holding the staged files in RAM.
for f in voices_once.sh speak_once.sh pen_cmd.sh; do
  sh -n "$b/$f" || exit 1
  [ -x "$b/$f" ] || { echo "$f is not executable"; exit 1; }
done
# every page the batch names must be complete: the pen's Qt has no parser here, so count braces
for f in CastleRoot.qml SettingsVoiceRow.qml VoicesPage.qml; do
  o=$(tr -cd '{' <"$b/$f" | wc -l); c=$(tr -cd '}' <"$b/$f" | wc -l)
  [ "$o" = "$c" ] || { echo "$f: $o braces open, $c close"; exit 1; }
done
[ "$(sqlite3 :memory: "select json_valid(cast(readfile('$b/voices.json') as text))")" = 1 ] || { echo "voices.json is not JSON"; exit 1; }
grep -q 'voices|voices-pick)' "$b/pen_cmd.sh" || { echo "the dispatcher has no voices"; exit 1; }
grep -q 'SettingsVoiceRow {' "$b/CastleRoot.qml" || { echo "the root does not dress the settings page"; exit 1; }
[ -x /userdata/vibewand/unified/stop_speech.sh ] || { echo "MISSING stop_speech.sh on flash: apply unified-1 first"; exit 1; }
echo "staged: $(ls "$b" | tr '\n' ' ')"
echo "the parts the pages need on flash: $(ls /userdata/vibewand/unified/CastleHome.qml /userdata/vibewand/unified/VolumeKeys.qml /userdata/vibewand/unified/VolumeKeys.js /userdata/vibewand/unified/SpellLook.js /userdata/vibewand/unified/stop_speech.sh 2>&1 | grep -c '/userdata') of 5"
echo "the plan key on the pen: $(grep -c '^ARK_PLAN_API_KEY=..' /userdata/vibewand/cloud.env 2>/dev/null) line"
