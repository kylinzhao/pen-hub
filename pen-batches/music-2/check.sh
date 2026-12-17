# Runs on the pen with $b holding the staged files in RAM. Nothing reaches
# flash before all of this passes: the syntax of every script under the pen's
# own ash, the server as an aarch64 program, and the library helper doing its
# work from RAM (a song filed from incoming/, listed, played for a moment,
# silenced, and found again from its kept place) with the pen's own mpg123,
# aplay, sqlite3 and flock. The hook is not in this: the flash's pen_cmd.sh
# has no lib-* line until this batch is on, so the last hop is read after the
# apply, not before it.
for f in "$b"/*.sh; do sh -n "$f" && echo "syntax ok: ${f##*/}" || { echo "BAD SYNTAX: ${f##*/}"; exit 1; }; done
hdr=$(head -c 20 "$b/sharehttpd" | od -An -tx1 | tr -d ' \n')
[ "$hdr" = 7f454c460201010000000000000000000200b700 ] && echo "ELF ok: sharehttpd ($(wc -c <"$b/sharehttpd" | tr -d ' ') bytes, aarch64)" || { echo "BAD ELF: sharehttpd"; exit 1; }
grep -q 'HEDWIG_MUST_NOT_BE_HERE' "$b/share-index.html" && { echo "the page is not ours"; exit 1; }
grep -q 'music/api' "$b/share-index.html" && echo "the page knows the music paths" || { echo "the page has no music paths"; exit 1; }
grep -q 'lib-\*) exec "\$UNIFIED/lib_once.sh"' "$b/pen_cmd.sh" && echo "the dispatcher has the lib-* line" || { echo "the dispatcher has no lib-* line"; exit 1; }

# The server, from RAM, on the loopback: the recorder's side and the music's.
w=/tmp/pen-batch-ram; rm -rf "$w"; mkdir -p "$w/music/incoming" "$w/rec" "$w/work"
"$b/sharehttpd" 127.0.0.1 18799 123456 "$w/rec" "$b/share-index.html" 30 >/dev/null 2>&1 </dev/null &
sp=$!
sleep 1
code=$(curl -4 -s -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:18799/123456/api/ping)
[ "$code" = 200 ] && echo "sharehttpd answers on 127.0.0.1:18799: $code" || { echo "sharehttpd did not answer: $code"; kill $sp 2>/dev/null; rm -rf "$w"; exit 1; }
page=$(curl -4 -s -m 3 http://127.0.0.1:18799/123456/ | grep -c 'tab-music')
[ "${page:-0}" -ge 1 ] && echo "the page carries the music tab ($page marks)" || { echo "the page has no music tab"; kill $sp 2>/dev/null; rm -rf "$w"; exit 1; }
kill $sp 2>/dev/null

# The helper, from RAM, with a song made here: lame makes one on the pen.
sox -n -r 44100 -c 2 -b 16 -L "$w/t.wav" synth 6 sine 440 vol -12 2>/dev/null
lame -b 128 --quiet "$w/t.wav" "$w/music/incoming/aaaabbbb.mp3" 2>/dev/null
[ -s "$w/music/incoming/aaaabbbb.mp3" ] || { echo "no song to file: the pen's sox or lame did not make one"; rm -rf "$w"; exit 1; }
lib() { LIB_DIR="$w/music" WORK="$w/work" UNIFIED="$b" SH=/bin/sh PROC=/proc RECORDER=/bin/true APLAY=aplay MPG=mpg123 SQLITE=sqlite3 FLOCK=flock sh "$b/lib_once.sh" "$@"; }
a=$(lib lib-add aaaabbbb)
echo "$a" | grep -q '"ok":true' && echo "filed: $a" || { echo "the helper did not file the song: $a"; rm -rf "$w"; exit 1; }
sleep 1.1
lame -b 128 --quiet "$w/t.wav" "$w/music/incoming/ccccdddd.mp3" 2>/dev/null
lib lib-add ccccdddd | grep -q '"ok":true' || { echo "the second song was not filed"; rm -rf "$w"; exit 1; }
l=$(lib lib-list 1)
echo "$l" | grep -q '"count":2' && echo "listed: $(echo "$l" | cut -c1-110)" || { echo "the list does not show two: $l"; rm -rf "$w"; exit 1; }
id=$(echo "$l" | sed 's/.*"id":"\([^"]*\)".*/\1/')
lib lib-play "$id" | grep -q '"playing"' || { echo "the player did not start"; rm -rf "$w"; exit 1; }
sleep 2
s=$(lib lib-state)
echo "$s" | grep -q '"phase":"playing"' && echo "playing: $s" || { echo "not playing after two seconds: $s"; rm -rf "$w"; exit 1; }
killall -q aplay 2>/dev/null
sleep 1.5
s=$(lib lib-state)
echo "$s" | grep -q '"phase":"stopped"' && echo "silenced, place kept: $s" || { echo "the silence was not noticed: $s"; rm -rf "$w"; exit 1; }
lib lib-play "$id" | grep -q "\"pos\":$(echo "$s" | sed 's/.*"pos":\([0-9]*\).*/\1/')" && echo "goes on from the kept place" || { echo "did not go on from the place"; rm -rf "$w"; exit 1; }
sleep 1
lib lib-stop | grep -q '"idle"' || { echo "the stop was not answered"; rm -rf "$w"; exit 1; }
sleep 0.5
[ "$(ps -ef | grep -c '[m]pg123 -q -s -v')" = 0 ] && echo "nothing of the chain is left" || { echo "a decoder is left running"; rm -rf "$w"; exit 1; }
lib lib-delete "$id" | grep -q '"ok":true' && echo "deleted" || { echo "not deleted"; rm -rf "$w"; exit 1; }
[ -x /usr/bin/flock ] && [ -x /usr/bin/mpg123 ] && [ -x /usr/bin/sqlite3 ] && echo "the pen's tools are where the helper looks" || { echo "a tool the helper needs is missing"; rm -rf "$w"; exit 1; }
rm -rf "$w"
echo "music-2: the pre-flight passed"
