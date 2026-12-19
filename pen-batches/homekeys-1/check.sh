# Runs on the pen with $b holding the staged files in RAM, flat: every file of
# the batch by its name, whatever folder it came from. Nothing reaches flash
# before this passes: the three QML files of the batch are staged, the holds
# open the two pages that are on flash already, and the home declares the keys.
echo "staged HomeKeys.qml: $(sha256sum "$b/HomeKeys.qml" | cut -c1-16), $(wc -c <"$b/HomeKeys.qml" | tr -d ' ') bytes"
# The keys arrive as DevManager's signals, and only the long ones are ours: a
# tap keeps stepping the volume the way the factory does.
grep -q "onLongVolUpPressed:" "$b/HomeKeys.qml" || { echo "the staged keys hear no long press of 音量加"; exit 1; }
grep -q "onLongVolDownPressed:" "$b/HomeKeys.qml" || { echo "the staged keys hear no long press of 音量减"; exit 1; }
grep -q "onVolDown:" "$b/HomeKeys.qml" && { echo "the staged keys would take a tap from the factory volume"; exit 1; }
grep -q "devManager.setVolume" "$b/HomeKeys.qml" && { echo "the staged keys would set a volume of their own"; exit 1; }
grep -q 'readonly property bool active: page !== null && page.visible' "$b/HomeKeys.qml" \
  || { echo "the staged keys act under the pages too"; exit 1; }
# The two pages the holds open are on flash already.
for p in MemoPage.qml RecorderPage.qml; do
  [ -s "/userdata/vibewand/unified/$p" ] || { echo "MISSING /userdata/vibewand/unified/$p, a hold opens it (apply the batch that carries it first)"; exit 1; }
done
echo "the pages a hold opens (语音速记, 录音) are on flash"
# The home declares the keys and the card's gold line of the hold.
grep -q "HomeKeys {" "$b/CastleHome.qml" || { echo "the staged home declares no keys"; exit 1; }
grep -q 'onMemoRequested: home.open("memo")' "$b/CastleHome.qml" || { echo "the staged home holds no 语音速记"; exit 1; }
grep -q 'onRecordRequested: home.open("record")' "$b/CastleHome.qml" || { echo "the staged home holds no 录音"; exit 1; }
grep -q "property real hold: 0" "$b/HomeTile.qml" || { echo "the staged card has no gold line of the hold"; exit 1; }
grep -q "readonly property int pageCount: 4" "$b/CastleHome.qml" || { echo "the staged home has not four pages"; exit 1; }
echo "the home holds a key for 语音速记 and one for 录音, four pages kept"
