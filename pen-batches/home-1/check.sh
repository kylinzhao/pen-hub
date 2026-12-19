# Runs on the pen with $b holding the staged files in RAM, flat: every file of
# the batch by its name, whatever folder it came from. Nothing reaches flash
# before this passes. What a picture shows (the layout with the pen's font) is
# made by tools/ui_preview/render_pen.sh from these same files and read by a
# person; here the pen says that the pages our own cards open have their
# pages on flash, that the home's parts, its melody and its pictures are
# staged, and prints which bytes these are. The home has four pages, three cards
# on the first and four on each of the others (the owner, 2026-12-15 and
# 2026-12-17).
echo "staged CastleHome.qml: $(sha256sum "$b/CastleHome.qml" | cut -c1-16), $(wc -c <"$b/CastleHome.qml" | tr -d ' ') bytes"
grep -q 'readonly property int pageCount: 6' "$b/CastleHome.qml" || { echo "the staged home has not four pages"; exit 1; }
n=0
for p in RecorderPage.qml TunerPage.qml OctaveHome.qml VoiceFxPage.qml RadioPage.qml \
         DictationPage.qml DictationRunPage.qml DictButton.qml Dictation.js; do
  [ -s "/userdata/vibewand/unified/$p" ] || { echo "MISSING /userdata/vibewand/unified/$p: a card of the home opens it (apply the batch that carries it first)"; exit 1; }
  n=$((n + 1))
done
echo "the $n pages that the cards of 说与听, 记录与设置 and 音乐 open are on flash"
grep -q "z: 1" "$b/CastleHome.qml" && echo "the pager is lifted above the area of the drag" || { echo "the pager would not take a tap"; exit 1; }
for p in HomeTile.qml SpellLook.js; do
  [ -s "$b/$p" ] || { echo "MISSING in the batch: $p, a part of the home"; exit 1; }
done
missing=0
for f in light.png frame.png med-46.png med-36-lit.png sig-dict.png sig-record.png sig-dictation.png \
       label-octave.png label-dictation.png title-0.png plate-tall.png plate-wide.png boot-chime.mp3; do
  [ -s "$b/$f" ] || { echo "MISSING in the batch: $f, a picture of the home"; missing=1; }
done
[ "$missing" = 0 ] || exit 1
echo "four pages of cards are staged with the melody: $(ls "$b" | grep -c '\.png$') pictures, $(wc -c <"$b/boot-chime.mp3" | tr -d ' ') bytes of melody"
