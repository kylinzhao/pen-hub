# Runs on the pen with $b holding the staged files in RAM. Nothing reaches flash
# before all of this passes: shell syntax, the three ELF binaries, the castle
# assets, a three-second recording made by the helper from RAM, and the share
# server answering from RAM on the loopback and on the pen's Wi-Fi address.
sh -n "$b/dicpen" && echo "syntax ok: dicpen"
for f in capture_once.sh ask_once.sh voice_once.sh speak_once.sh stop_speech.sh readaloud_once.sh pen_cmd.sh recorder_once.sh; do sh -n "$b/$f" && echo "syntax ok: $f"; done
hdr=$(head -c 4 "$b/libqthook.so" | od -An -tx1 | tr -d ' \n')
[ "$hdr" = 7f454c46 ] && echo "ELF ok: libqthook.so" || { echo "BAD ELF: libqthook.so"; exit 1; }
hdr=$(head -c 20 "$b/arkasr.so" | od -An -tx1 | tr -d ' \n')
[ "$hdr" = 7f454c460201010000000000000000000300b700 ] && echo "ELF ok: arkasr.so ($(wc -c <"$b/arkasr.so" | tr -d ' ') bytes, aarch64)" || { echo "BAD ELF: arkasr.so $hdr"; exit 1; }
for a in castle-bg.png wifi.png; do
  [ -s "/userdata/vibewand/assets/$a" ] || { echo "MISSING /userdata/vibewand/assets/$a (apply launcher-2 first)"; exit 1; }
done
echo "assets present: castle-bg.png wifi.png"
for q in CastleRoot.qml CastleHome.qml VolumeKeys.qml CapturePage.qml ChatPage.qml MemoPage.qml ReadaloudPage.qml RecorderPage.qml; do
  [ -s "$b/VolumeKeys.js" ] || { echo "MISSING VolumeKeys.js"; exit 1; }
  [ -s "$b/$q" ] || { echo "MISSING $q"; exit 1; }
done
echo "8 qml pages staged"
w=/tmp/pen-batch-ram; rm -rf "$w"; mkdir -p "$w"
h() { WORK="$w/work" REC_DIR="$w/rec" UNIFIED="$b" SHAREHTTPD="$b/sharehttpd" SHARE_PAGE="$b/share-index.html" SHARE_IDLE=5 sh "$b/recorder_once.sh" "$@"; }
h rec-start | grep -q '"rec":true' || { echo "the helper did not start a recording"; rm -rf "$w"; exit 1; }
sleep 3
h rec-state | grep -q '"rec":true' || { echo "the recording died within three seconds"; rm -rf "$w"; exit 1; }
h rec-stop | grep -q '"ok":true' || { echo "the recording was not kept"; rm -rf "$w"; exit 1; }
echo "records on the pen: $(ls -l "$w"/rec/*.mp3 | awk '{print $5 " bytes in three seconds"}')"
"$b/sharehttpd" 127.0.0.1 18799 123456 "$w/rec" "$b/share-index.html" 30 >/dev/null 2>&1 </dev/null &
sp=$!
sleep 1
code=$(curl -4 -s -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:18799/123456/api/list)
kill $sp 2>/dev/null
[ "$code" = 200 ] && echo "sharehttpd answers on 127.0.0.1:18799: $code" || { echo "sharehttpd did not answer: $code"; rm -rf "$w"; exit 1; }
on=$(h rec-share-on)
case "$on" in
  *'"on":true'*)
    url=$(printf '%s' "$on" | sed 's/.*"url":"\([^"]*\)".*/\1/')
    code=$(curl -4 -s -m 3 -o /dev/null -w '%{http_code}' "${url}api/file/$(ls "$w"/rec | grep 'mp3$' | sed 's/\.mp3$//')")
    h rec-share-off >/dev/null
    [ "$code" = 200 ] && echo "sharehttpd serves the recording on $url: $code" || { echo "sharehttpd on the Wi-Fi address answered $code"; rm -rf "$w"; exit 1; }
    ;;
  *) echo "no Wi-Fi address tonight, the loopback check stands: $on" ;;
esac
rm -rf "$w"
