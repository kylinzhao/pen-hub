# Runs on the pen with $b holding the staged files in RAM, flat. Nothing reaches
# flash before this passes: the three shell files parse under the pen's ash, the
# helper is executable and answers dict-sources with its directory in RAM (the
# stock database is only read), the dispatcher hands the dict-* verbs to it,
# housekeeping starts the sync once a minute, and the pages are in the batch.
for f in dict_once.sh pen_cmd.sh housekeeping.sh; do
  sh -n "$b/$f" || { echo "$f does not parse under this sh"; exit 1; }
done
# The mode comes from the manifest at the write: a file that travelled in pieces
# is joined in RAM without it, so it is made executable here for the run below.
chmod 755 "$b/dict_once.sh"
grep -q 'dict-\*) exec "$UNIFIED/dict_once.sh" "$verb" ;;' "$b/pen_cmd.sh" || { echo "the dispatcher does not hand dict-* to the helper"; exit 1; }
grep -q 'dict_once.sh" dict-sync' "$b/housekeeping.sh" || { echo "housekeeping does not start the sync"; exit 1; }
for f in DictationPage.qml DictationRunPage.qml DictButton.qml Dictation.js; do
  [ -s "$b/$f" ] || { echo "MISSING in the batch: $f"; exit 1; }
done
p=$(mktemp -d /tmp/dict-check.XXXXXX)
answer=$(DICT_DIR="$p/dictation" WORK="$p/work" "$b/dict_once.sh" dict-sources 2>"$p/err"); rc=$?
err=$(head -3 "$p/err" 2>/dev/null)
rm -rf "$p"
[ "$rc" = 0 ] || { echo "dict-sources ended with $rc: $err"; exit 1; }
case "$answer" in
  *'"ok":true'*) echo "the helper answers from RAM: $(echo "$answer" | cut -c1-160)" ;;
  *) echo "dict-sources did not answer from RAM: $answer"; exit 1 ;;
esac
echo "staged dict_once.sh: $(sha256sum "$b/dict_once.sh" | cut -c1-16); on flash: $(sha256sum /userdata/vibewand/unified/dict_once.sh 2>/dev/null | cut -c1-16)"
echo "staged pen_cmd.sh: $(sha256sum "$b/pen_cmd.sh" | cut -c1-16); on flash: $(sha256sum /userdata/vibewand/unified/pen_cmd.sh 2>/dev/null | cut -c1-16)"
echo "staged housekeeping.sh: $(sha256sum "$b/housekeeping.sh" | cut -c1-16); on flash: $(sha256sum /userdata/vibewand/housekeeping.sh 2>/dev/null | cut -c1-16)"
