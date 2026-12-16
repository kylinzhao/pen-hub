# Runs on the pen with $b holding the staged file in RAM.
sh -n "$b/voices_once.sh" || exit 1
[ -x "$b/voices_once.sh" ] || { echo "voices_once.sh is not executable"; exit 1; }
grep -q '"$attempt" -lt 2' "$b/voices_once.sh" || { echo "the helper does not try a stalled sample again"; exit 1; }
[ -s /userdata/vibewand/unified/voices.json ] || { echo "MISSING voices.json on flash: apply voices-1 first"; exit 1; }
echo "staged voices_once.sh: $(sha256sum "$b/voices_once.sh" | cut -c1-16); on flash: $(sha256sum /userdata/vibewand/unified/voices_once.sh | cut -c1-16)"
