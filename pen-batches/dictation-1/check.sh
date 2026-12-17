# Runs on the pen with $b holding the staged files in RAM, flat: every file of
# the batch by its name, whatever folder it came from. Nothing reaches flash
# before this passes: the three shell files parse under the pen's ash, the
# helper answers dict-sources with its directory in RAM (the stock database is
# only read), the dispatcher hands the dict-* verbs to it, housekeeping starts
# the sync once a minute, the home keeps four pages and its parts are on flash,
# and the pictures are staged beside the ones the home already draws with.
for f in dict_once.sh pen_cmd.sh housekeeping.sh; do
  sh -n "$b/$f" || { echo "$f does not parse under this sh"; exit 1; }
done
# The mode comes from the manifest at the write: a file that travelled in pieces
# is joined in RAM without it, so it is made executable here for the run below.
chmod 755 "$b/dict_once.sh"
grep -q 'dict-\*) exec "$UNIFIED/dict_once.sh" "$verb" ;;' "$b/pen_cmd.sh" || { echo "the dispatcher does not hand dict-* to the helper"; exit 1; }
grep -q 'dict_once.sh" dict-sync' "$b/housekeeping.sh" || { echo "housekeeping does not start the sync"; exit 1; }
for f in DictationPage.qml DictationRunPage.qml DictButton.qml Dictation.js CastleHome.qml; do
  [ -s "$b/$f" ] || { echo "MISSING in the batch: $f"; exit 1; }
done
echo "staged CastleHome.qml: $(sha256sum "$b/CastleHome.qml" | cut -c1-16), $(wc -c <"$b/CastleHome.qml" | tr -d ' ') bytes"
grep -q 'readonly property int pageCount: 4' "$b/CastleHome.qml" || { echo "the staged home has not four pages"; exit 1; }
grep -q "z: 1" "$b/CastleHome.qml" && echo "the pager is lifted above the area of the drag" || { echo "the pager would not take a tap"; exit 1; }
for p in HomeTile.qml SpellLook.js; do
  [ -s "/userdata/vibewand/unified/$p" ] || { echo "MISSING on flash: /userdata/vibewand/unified/$p, a part of the home (apply home-1 first)"; exit 1; }
done
staged=0
for f in sig-dictation.png label-dictation.png glow-dictation.png title-0.png \
         sig-words.png label-words.png glow-words.png sig-history.png label-history.png glow-history.png \
         sig-settings.png label-settings.png glow-settings.png; do
  [ -s "$b/$f" ] || { echo "MISSING in the batch: $f, a picture of the home"; exit 1; }
  staged=$((staged + 1))
done
missing=0
for f in frame.png light.png med-46.png med-36.png med-46-lit.png med-36-lit.png plate-tall.png plate-wide.png \
         plate-tall-lit.png plate-wide-lit.png halo-44.png halo-54.png sig-wifi.png \
         sig-dict.png sig-chat.png sig-record.png sig-translate.png sig-memo.png sig-capture.png sig-tuner.png sig-octave.png \
         sig-voicefx.png sig-radio.png title-1.png title-2.png title-3.png; do
  [ -s "/userdata/vibewand/assets/home/$f" ] || { echo "MISSING on flash: /userdata/vibewand/assets/home/$f, a picture of the home"; missing=1; }
done
[ "$missing" = 0 ] || exit 1
[ -s /userdata/vibewand/assets/boot-chime.mp3 ] || { echo "MISSING on flash: /userdata/vibewand/assets/boot-chime.mp3, the melody"; exit 1; }
echo "the home's other pictures and its melody are on flash; $staged pictures are staged"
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
