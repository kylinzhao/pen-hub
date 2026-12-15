# Runs on the pen with $b holding the five staged files in RAM. The helper
# records three seconds with the pen's own arecord and lame, and the server
# answers on the loopback, before a byte reaches flash.
sh -n "$b/recorder_once.sh" && echo "syntax ok: recorder_once.sh"
sh -n "$b/voice_once.sh" && echo "syntax ok: voice_once.sh"
hdr=$(head -c 20 "$b/sharehttpd" | od -An -tx1 | tr -d ' \n')
[ "$hdr" = 7f454c460201010000000000000000000200b700 ] && echo "ELF ok: sharehttpd ($(wc -c <"$b/sharehttpd" | tr -d ' ') bytes, aarch64)" || { echo "BAD ELF: sharehttpd $hdr"; exit 1; }
grep -q 'rec-\*)' /userdata/vibewand/unified/pen_cmd.sh && echo "dispatcher on the pen hands rec-* to the helper" || { echo "the dispatcher on the pen has no rec-* line"; exit 1; }
grep -q "z: 1" "$b/CastleHome.qml" && echo "the pager is lifted above the area of the drag" || { echo "the pager would not take a tap"; exit 1; }
w=/tmp/pen-batch-ram; rm -rf "$w"; mkdir -p "$w"
h() { WORK="$w/work" REC_DIR="$w/rec" UNIFIED="$b" SHAREHTTPD="$b/sharehttpd" SHARE_PAGE=/userdata/vibewand/unified/share-index.html SHARE_IDLE=5 sh "$b/recorder_once.sh" "$@"; }
h rec-start | grep -q '"rec":true' || { echo "the helper did not start a recording"; rm -rf "$w"; exit 1; }
sleep 3
h rec-state | grep -q '"rec":true' || { echo "the recording died within three seconds"; rm -rf "$w"; exit 1; }
h rec-stop | grep -q '"ok":true' || { echo "the recording was not kept"; rm -rf "$w"; exit 1; }
echo "records on the pen: $(ls -l "$w"/rec/*.mp3 | awk '{print $5 " bytes in three seconds"}')"
"$b/sharehttpd" 127.0.0.1 18799 123456 "$w/rec" /userdata/vibewand/unified/share-index.html 30 >/dev/null 2>&1 </dev/null &
sp=$!
sleep 1
code=$(curl -4 -s -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:18799/123456/api/list)
kill $sp 2>/dev/null
[ "$code" = 200 ] && echo "sharehttpd answers on 127.0.0.1:18799: $code" || { echo "sharehttpd did not answer: $code"; rm -rf "$w"; exit 1; }
rm -rf "$w"
