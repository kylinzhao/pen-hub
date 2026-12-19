# Runs on the pen with $b holding the staged files in RAM, flat: every file of
# the batch by its name, whatever folder it came from. Nothing reaches flash
# before this passes: the three QML files are staged, the home tells the page
# it opens to begin, and both pages know how.
echo "staged CastleHome.qml: $(sha256sum "$b/CastleHome.qml" | cut -c1-16), $(wc -c <"$b/CastleHome.qml" | tr -d ' ') bytes"
grep -q "function openAndBegin(key)" "$b/CastleHome.qml" || { echo "the staged home has no openAndBegin"; exit 1; }
grep -q "top.beginByKey()" "$b/CastleHome.qml" || { echo "the staged home never tells the page to begin"; exit 1; }
grep -q 'onMemoRequested: home.openAndBegin("memo")' "$b/CastleHome.qml" || { echo "the staged home holds no 语音速记 that begins"; exit 1; }
grep -q 'onRecordRequested: home.openAndBegin("record")' "$b/CastleHome.qml" || { echo "the staged home holds no 录音 that begins"; exit 1; }
grep -q 'readonly property int pageCount: 6' "$b/CastleHome.qml" || { echo "the staged home has not six pages"; exit 1; }
grep -q "function beginByKey()" "$b/MemoPage.qml" || { echo "the staged memo cannot begin"; exit 1; }
grep -q "onTalkReleased: memo.stopRecording()" "$b/MemoPage.qml" || { echo "the staged memo would not stop on the key's release"; exit 1; }
grep -q "function beginByKey()" "$b/RecorderPage.qml" || { echo "the staged recorder cannot begin"; exit 1; }
# The keys themselves are homekeys-1's, on flash already.
[ -s /userdata/vibewand/unified/HomeKeys.qml ] || { echo "MISSING /userdata/vibewand/unified/HomeKeys.qml (apply homekeys-1 first)"; exit 1; }
echo "the home opens a hold's page and begins it; the memo saves on the release, the recorder ends on a tap"
