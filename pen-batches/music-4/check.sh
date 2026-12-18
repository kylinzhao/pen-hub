# Runs on the pen with $b holding the staged files in RAM. Nothing reaches
# flash before all of this passes: the helper starts the recorder's real share
# server with the library's folder and the page it serves answers, then it is
# stopped; the page carries its notice and is a page of the stock stack.
sh -n "$b/lib_once.sh" && echo "syntax ok: lib_once.sh" || { echo "BAD SYNTAX: lib_once.sh"; exit 1; }
grep -q 'rec-${verb#lib-}' "$b/lib_once.sh" && echo "the share verbs pass rec-" || { echo "the share verbs still pass the bare word"; exit 1; }
grep -q '传歌没有开始' "$b/LibraryPage.qml" && echo "the page says why a share was refused" || { echo "the page keeps a refusal to itself"; exit 1; }
grep -q 'import "qrc:/sogou/qmls/AppUI"' "$b/LibraryPage.qml" && grep -q 'hideStockStatusBar: true' "$b/LibraryPage.qml" || { echo "not a page of the stock stack"; exit 1; }
# the real thing, from RAM: the fixed helper, the pen's recorder, the pen's server
W=/tmp/pen-batch-ram; rm -rf "$W"; mkdir -p "$W/work"
export WORK="$W/work" LIB_DIR=/mnt/sdcard/vibewand/music UNIFIED=/userdata/vibewand/unified RECORDER=/userdata/vibewand/unified/recorder_once.sh
on=$(sh "$b/lib_once.sh" lib-share-on)
echo "$on" | grep -q '"on":true' && echo "lib-share-on: $on" || { echo "the server did not start: $on"; rm -rf "$W"; exit 1; }
# The server binds the pen's Wi-Fi address, as the recorder starts it: ask it there.
t=$(cat "$WORK/share.token" 2>/dev/null)
ip=$(cat "$WORK/share.ip" 2>/dev/null)
code=$(curl -4 -s -m 4 -o /dev/null -w '%{http_code}' "http://$ip/$t/")
[ "$code" = 200 ] && echo "the page answers: $code" || { echo "the page did not answer: $code"; sh "$b/lib_once.sh" lib-share-off >/dev/null; rm -rf "$W"; exit 1; }
sh "$b/lib_once.sh" lib-share-off | grep -q '"on":false' && echo "lib-share-off: stopped" || { echo "the server was not stopped"; rm -rf "$W"; exit 1; }
rm -rf "$W"
unset WORK LIB_DIR UNIFIED RECORDER
echo "music-4: the pre-flight passed"
