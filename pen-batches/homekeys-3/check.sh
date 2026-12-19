# Runs on the pen with $b holding the staged files in RAM, flat: every file of
# the batch by its name, whatever folder it came from. Nothing reaches flash
# before this passes: the staged home gives the keys instance the id its own
# handler uses — the ReferenceError the pen logged at 17:22 must not come back.
echo "staged CastleHome.qml: $(sha256sum "$b/CastleHome.qml" | cut -c1-16), $(wc -c <"$b/CastleHome.qml" | tr -d ' ') bytes"
grep -q "HomeKeys {" "$b/CastleHome.qml" || { echo "the staged home declares no keys"; exit 1; }
grep -A1 "HomeKeys {" "$b/CastleHome.qml" | grep -q "id: homeKeys" || { echo "the staged keys instance has no id: homeKeys"; exit 1; }
grep -q "function openAndBegin(key)" "$b/CastleHome.qml" || { echo "the staged home lost openAndBegin"; exit 1; }
grep -q 'readonly property int pageCount: 6' "$b/CastleHome.qml" || { echo "the staged home has not six pages"; exit 1; }
echo "the hold's handler can name the keys instance; openAndBegin kept, six pages"
