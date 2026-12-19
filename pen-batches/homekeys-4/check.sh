# Runs on the pen with $b holding the staged files in RAM, flat: every file of
# the batch by its name, whatever folder it came from. Nothing reaches flash
# before this passes: the staged keys open the recorder after 50 hundredths
# (about five seconds in the hand) and the memo after 25, and keep the id the
# hold's handler uses.
echo "staged HomeKeys.qml: $(sha256sum "$b/HomeKeys.qml" | cut -c1-16), $(wc -c <"$b/HomeKeys.qml" | tr -d ' ') bytes"
grep -q 'return key === "up" ? 25 : 50' "$b/HomeKeys.qml" || { echo "the staged keys hold the recorder for the old ten seconds"; exit 1; }
grep -q "id: homeKeys" /userdata/vibewand/unified/CastleHome.qml || { echo "MISSING id: homeKeys on flash (apply homekeys-3 first)"; exit 1; }
echo "the recorder opens at five seconds, the memo at three"
