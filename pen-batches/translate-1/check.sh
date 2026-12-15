# Runs on the pen with $b holding the staged files in RAM.
[ -s /userdata/vibewand/unified/VolumeKeys.qml ] || { echo "MISSING VolumeKeys.qml on flash: apply keys-1 first"; exit 1; }
[ -x /userdata/vibewand/unified/arkasr.so ] || [ -s /userdata/vibewand/unified/arkasr.so ] || { echo "MISSING arkasr.so: the plan's ear"; exit 1; }
for f in translate_once.sh hear_once.sh voice_once.sh speak_once.sh pen_cmd.sh; do sh -n "$b/$f" || exit 1; [ -x "$b/$f" ] || { echo "$f is not executable"; exit 1; }; done
grep -q 'tr-start|tr-stop)' "$b/pen_cmd.sh" || { echo "the dispatcher has no tr-start"; exit 1; }
grep -q '"page",  "TranslatePage.qml"' "$b/CastleHome.qml" || { echo "the home does not open our page"; exit 1; }
echo "the five cards of the second page still have their pages: $(for p in RecorderPage.qml TunerPage.qml OctaveHome.qml VoiceFxPage.qml RadioPage.qml; do [ -s /userdata/vibewand/unified/$p ] && printf 'ok '; done)"
echo "staged: $(ls "$b" | tr '\n' ' ')"
