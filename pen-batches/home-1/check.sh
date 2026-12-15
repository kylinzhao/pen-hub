# Runs on the pen with $b holding the staged file in RAM. Nothing reaches flash
# before this passes. What a picture shows (the layout with the pen's font) is
# made on the Mac by tools/pen_home_shot.sh from this same file and read by a
# person; here the pen says that the five cards of its second page have their
# pages on flash, and prints which bytes these are.
echo "staged CastleHome.qml: $(sha256sum "$b/CastleHome.qml" | cut -c1-16), $(wc -c <"$b/CastleHome.qml" | tr -d ' ') bytes"
grep -q 'readonly property var cards' "$b/CastleHome.qml" || { echo "the staged home has no table of cards"; exit 1; }
n=0
for p in RecorderPage.qml TunerPage.qml OctaveHome.qml VoiceFxPage.qml RadioPage.qml; do
  [ -s "/userdata/vibewand/unified/$p" ] || { echo "MISSING /userdata/vibewand/unified/$p: the home's second page opens it (apply music-1 first)"; exit 1; }
  n=$((n + 1))
done
echo "the $n pages of the second page are on flash"
grep -q "z: 1" "$b/CastleHome.qml" && echo "the pager is lifted above the area of the drag" || { echo "the pager would not take a tap"; exit 1; }
