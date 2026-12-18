# Runs on the pen with $b holding the staged files in RAM. Nothing reaches
# flash before all of this passes. The pages' look under the pen's own Qt is
# not read here: tools/ui_preview/render_pen.sh draws the home's page, the
# player and the list from RAM before this batch is applied, and the three
# pictures are its evidence (docs/verification.md).
for f in "$b"/*.qml; do
    [ -s "$f" ] || { echo "MISSING ${f##*/}"; exit 1; }
done
[ -s "$b/PenKit.js" ] || { echo "MISSING PenKit.js"; exit 1; }
# Every page is JavaScript 5 with the stock imports and the stack's pop, as the tests hold them.
for f in "$b"/LibraryPage.qml "$b"/TrackListPage.qml "$b"/CastleHome.qml; do
    grep -q 'import "qrc:/sogou/qmls/AppUI"' "$f" && grep -q 'hideStockStatusBar: true' "$f" || { echo "not a page of the stock stack: ${f##*/}"; exit 1; }
done
# the two pages under the home have a way back; the home is the root and has none
for f in "$b"/LibraryPage.qml "$b"/TrackListPage.qml; do
    grep -q 'PenSettings.pageStack.pop()' "$f" || { echo "no way back: ${f##*/}"; exit 1; }
done
grep -q '"LibraryPage.qml"' "$b/CastleHome.qml" && grep -q '"library",   "我的音乐"' "$b/CastleHome.qml" || { echo "the home has no library card"; exit 1; }
grep -q '"TrackListPage.qml"' "$b/LibraryPage.qml" && grep -q '"player-state"' "$b/LibraryPage.qml" || { echo "the player does not open the list or read the state"; exit 1; }
grep -q 'ReadaloudPage' "$b/CastleHome.qml" && { echo "the home still has 朗读: the trunk's drop is not in this batch"; exit 1; }
# the kit carries the onerror both callers need: a page must never wait for an answer that will not come
grep -c 'xhr.onerror' "$b/PenKit.js" | grep -qx 2 || { echo "PenKit lacks an onerror"; exit 1; }
# the pictures are PNGs under the cable's limit, and the home names each one.
# The tool stages a batch flat, each file by its basename: home/x.png is $b/x.png.
for k in sig-library glow-library label-library sig-history; do
    f="$b/$k.png"
    [ -s "$f" ] || { echo "MISSING $k.png"; exit 1; }
    [ "$(head -c 8 "$f" | od -An -tx1 | tr -d ' \n')" = 89504e470d0a1a0a ] || { echo "BAD PNG: $k"; exit 1; }
    [ "$(wc -c <"$f")" -lt 49152 ] || { echo "TOO BIG: $k"; exit 1; }
done
echo "music-3: the pre-flight passed"
