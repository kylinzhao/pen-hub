# Runs on the pen with $b holding the staged files in RAM, flat: every file of
# the batch by its name, whatever folder it came from. Nothing reaches flash
# before this passes: the staged home has no 朗读 card, the home on flash is
# the trunk's of 2026-12-16 (another session's home would be written over
# else), the three pages 说与听 opens are on flash, and no RAM mount of
# another session covers the folder that would be written to.
if grep -qE " /userdata/vibewand(/unified)? " /proc/mounts; then
  echo "a RAM mount covers /userdata/vibewand: another session is testing from RAM, and nothing written here would reach flash"
  exit 1
fi
grep -q '"read"' "$b/CastleHome.qml" && { echo "the staged home still has the 朗读 card"; exit 1; }
grep -q 'ReadaloudPage' "$b/CastleHome.qml" && { echo "the staged home still opens ReadaloudPage.qml"; exit 1; }
# The trunk's home of 2026-12-16 (b39bc1c), the one this batch was cut against.
want=60faf7dee5e8b5d5b04bbf88ba3bfc11dab6f0e662c44f5b14739729d9a5610e
have=$(sha256sum /userdata/vibewand/unified/CastleHome.qml 2>/dev/null | cut -c1-64)
[ "$have" = "$want" ] || { echo "the home on flash is $(echo "$have" | cut -c1-16), not the trunk's of 2026-12-16: another session changed it, and this batch would write over it. Merge first; nothing was written"; exit 1; }
for p in ChatPage.qml MemoPage.qml RecorderPage.qml; do
  [ -s "/userdata/vibewand/unified/$p" ] || { echo "MISSING /userdata/vibewand/unified/$p: a card of 说与听 opens it (apply unified-1 first)"; exit 1; }
done
missing=0
for n in sig-chat glow-chat label-chat sig-memo glow-memo label-memo sig-record glow-record label-record; do
  [ -s "$b/$n.png" ] || { echo "MISSING in the batch: $n.png, a picture of 说与听"; missing=1; }
done
[ "$missing" = 0 ] || exit 1
echo "staged CastleHome.qml: $(sha256sum "$b/CastleHome.qml" | cut -c1-16), on flash: $(echo "$have" | cut -c1-16), the trunk's of 2026-12-16"
echo "the dispatcher on the pen: $(sha256sum /userdata/vibewand/unified/pen_cmd.sh 2>/dev/null | cut -c1-16) (left as it is; it may still name readaloud, which nothing calls)"
