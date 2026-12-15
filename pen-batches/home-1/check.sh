# Runs on the pen with $b holding the staged files in RAM. Nothing reaches flash
# before this passes. What a picture shows (the layout with the pen's font) is
# made by tools/ui_preview/render_pen.sh from these same files and read by a
# person; here the pen says that the five cards of its second page have their
# pages on flash, that every picture the home names is staged, and prints which
# bytes these are.
echo "staged CastleHome.qml: $(sha256sum "$b/CastleHome.qml" | cut -c1-16), $(wc -c <"$b/CastleHome.qml" | tr -d ' ') bytes"
grep -q 'readonly property var cards' "$b/CastleHome.qml" || { echo "the staged home has no table of cards"; exit 1; }
n=0
for p in RecorderPage.qml TunerPage.qml OctaveHome.qml VoiceFxPage.qml RadioPage.qml; do
  [ -s "/userdata/vibewand/unified/$p" ] || { echo "MISSING /userdata/vibewand/unified/$p: the home's second page opens it (apply music-1 first)"; exit 1; }
  n=$((n + 1))
done
echo "the $n pages of the second page are on flash"
grep -q "z: 1" "$b/CastleHome.qml" && echo "the pager is lifted above the area of the drag" || { echo "the pager would not take a tap"; exit 1; }
for p in SpellTile.qml SpellCard.qml SpellLook.js; do
  [ -s "$b/$p" ] || { echo "MISSING in the batch: $p, a part of the home"; exit 1; }
done
look=$(sed -n 's/^    property string look: "\([a-z]*\)".*/\1/p' "$b/CastleHome.qml" | head -1)
[ -n "$look" ] && [ -s "$b/spells/$look/bg.png" ] || { echo "MISSING in the batch: spells/$look/bg.png, the ground of the home's look"; exit 1; }
missing=0
for f in bg sigil-wifi; do
  [ -s "$b/spells/$look/$f.png" ] || { echo "MISSING in the batch: spells/$look/$f.png"; missing=1; }
done
[ "$missing" = 0 ] || exit 1
[ -s "$b/boot-chime.mp3" ] || { echo "MISSING in the batch: boot-chime.mp3, the melody of the home"; exit 1; }
echo "the melody is staged: $(wc -c <"$b/boot-chime.mp3" | tr -d ' ') bytes"
echo "the look $look is staged: $(ls "$b/spells/$look" | wc -l | tr -d ' ') pictures, $(du -sk "$b/spells/$look" | cut -f1) KB"
