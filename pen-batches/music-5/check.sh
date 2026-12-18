# Runs on the pen with $b holding the staged files in RAM. Nothing reaches
# flash before all of this passes, in three looks at the real thing:
#  1. the helper from RAM files a song that has no tag and is given a file's
#     name after the part's: the song is named after the file on the phone;
#  2. with no name given, it keeps the old way (the part's name), and a song
#     with a tag keeps its tag;
#  3. the server from RAM hands the real hook the part's name, a tab, and the
#     file's name (the helper on the flash answers bad_id and touches nothing).
# A song is made on the pen with sox and lame; the library and the work folder
# are in RAM, and the library on the flash is compared before and after.
W=/tmp/pen-batch-ram; rm -rf "$W"; mkdir -p "$W/music/incoming" "$W/work"
L=/mnt/sdcard/vibewand/music/library.tsv
before=$(sha256sum "$L" | cut -c1-64)
fail() { echo "$1"; rm -rf "$W"; exit 1; }
sh -n "$b/lib_once.sh" && echo "syntax ok: lib_once.sh" || fail "BAD SYNTAX: lib_once.sh"
grep -q 'X-Filename' "$b/share-index.html" || fail "the page does not send the file's name"
sox -q -n -r 22050 -c 1 -L "$W/tone.wav" synth 2 sine 440 2>/dev/null || fail "sox could not make a tone"
lame --quiet -m mono "$W/tone.wav" "$W/plain.mp3" 2>/dev/null || fail "lame could not make a song"
# A tag written by hand in front of the audio: an ID3v2.3 block with one TIT2
# frame in UTF-8, its text ended by a zero as the spec allows (the helper reads
# the frame's whole length after the encoding byte, zero included). lame's --tt
# writes an empty TIT2 on the pen, so the block is written here.
{ printf 'ID3\003\000\000\000\000\000\027TIT2\000\000\000\015\000\000\003tagged song\000'
  cat "$W/plain.mp3"; } >"$W/tagged.mp3"
rm -f "$W/tone.wav"
echo "tags in the plain song: $(strings -n 4 "$W/plain.mp3" | grep -c '^TIT2$'), in the tagged one: $(strings -n 4 "$W/tagged.mp3" | grep -c '^TIT2$')"
export WORK="$W/work" LIB_DIR="$W/music" UNIFIED=/userdata/vibewand/unified RECORDER=/userdata/vibewand/unified/recorder_once.sh
# 1. no tag, a name from the phone after a tab: the title is that name, without .MP3
cp "$W/plain.mp3" "$W/music/incoming/aaaaaa01.mp3"
a=$(sh "$b/lib_once.sh" lib-add "$(printf 'aaaaaa01\t小星星 第二首.MP3')" 2>/dev/null)
echo "1 helper: $a"
echo "$a" | grep -q '"ok":true' || fail "the helper did not file the song: $a"
echo "$a" | grep -q '"title":"小星星 第二首"' || fail "the song is not named after its file: $a"
# 2a. no tag, no name given: the old way, the part's name
cp "$W/plain.mp3" "$W/music/incoming/bbbbbb02.mp3"
a=$(sh "$b/lib_once.sh" lib-add bbbbbb02 2>/dev/null)
echo "2a helper, no name: $a"
echo "$a" | grep -q '"title":"bbbbbb02"' || fail "a song with no name given is not named after its part: $a"
# 2b. a tag: the tag wins over the file's name
cp "$W/tagged.mp3" "$W/music/incoming/cccccc03.mp3"
a=$(sh "$b/lib_once.sh" lib-add "$(printf 'cccccc03\t别的名字.mp3')" 2>/dev/null)
echo "2b helper, a tag: $a"
echo "$a" | grep -q '"ok":true' || fail "the tagged song was not filed: $a"
echo "$a" | grep -q '"title":"tagged song"' || fail "a tag does not win over the file's name: $a"
echo "the lines written: $(wc -l <"$W/music/library.tsv" | tr -d ' ')"
cut -f1,3 "$W/music/library.tsv"
unset WORK LIB_DIR UNIFIED RECORDER
# 3. the server from RAM, given the real hook's port: what it hands over
P=18091
( trap '' HUP
  MUSIC_DIR="$W/music" WORK="$W/work" HOOK_PORT=18791 exec "$b/sharehttpd" 127.0.0.1 $P musicchk "$W/music" "$b/share-index.html" 120 ) >"$W/server.log" 2>&1 </dev/null &
sleep 1
netstat -ltn | grep -q ":$P " || fail "the server did not start: $(cat "$W/server.log")"
code=$(curl -4 -s -m 8 -o "$W/answer" -w '%{http_code}' -X POST --data-binary @"$W/plain.mp3" -H 'Content-Type: audio/mpeg' -H 'X-Filename: %E5%B0%8F%E6%98%9F%E6%98%9F.mp3' "http://127.0.0.1:$P/musicchk/music/api/upload")
handed=$(od -An -c /tmp/vibewand-pen-cmd/lib-add.in | tr -s ' ' | tr -d '\n')
echo "3 server: http $code $(cat "$W/answer"); the hook was handed: $handed"
[ "$code" = 200 ] || fail "the upload did not answer"
echo "$handed" | grep -q '\\t.*345 260 217 346 230 237 346 230 237 \. m p 3' || fail "the server did not hand the file's name to the hook"
# 3b. the same with no name sent: the part's name alone, as a page of before this batch sends it
code=$(curl -4 -s -m 8 -o "$W/answer" -w '%{http_code}' -X POST --data-binary @"$W/plain.mp3" -H 'Content-Type: audio/mpeg' "http://127.0.0.1:$P/musicchk/music/api/upload")
handed=$(od -An -c /tmp/vibewand-pen-cmd/lib-add.in | tr -s ' ' | tr -d '\n')
marks=$(cat /tmp/vibewand-pen-cmd/lib-add.in)
echo "3b server, no name: http $code; the hook was handed: $handed"
[ "$code" = 200 ] || fail "the upload without a name did not answer"
echo "$handed" | grep -q '\\t' && fail "a tab was handed over with no name sent"
case "$marks" in ????????) ;; *) fail "the hook was not handed a part's name alone: $marks" ;; esac
case "$marks" in *[!a-z0-9]*) fail "not a part's name: $marks" ;; esac
for p in /proc/[0-9]*; do c=$(tr '\0' ' ' <$p/cmdline 2>/dev/null) 2>/dev/null; case "$c" in *sharehttpd\ 127.0.0.1\ $P\ musicchk*) kill "${p#/proc/}" 2>/dev/null ;; esac; done
rm -f /tmp/vibewand-pen-cmd/lib-add.in
after=$(sha256sum "$L" | cut -c1-64)
rm -rf "$W"
[ "$before" = "$after" ] || fail "the library on the flash changed"
echo "the library on the flash is as it was"
echo "music-5: the pre-flight passed"
