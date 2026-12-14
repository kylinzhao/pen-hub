# Runs on the pen with $b holding the staged files in RAM. Nothing reaches flash
# before all of this passes: the syntax of every script, the three binaries, the
# castle assets, the recorder (a three-second recording made by its helper from
# RAM, and the share server answering from RAM on the loopback and on the pen's
# Wi-Fi address), and the engine (it starts, makes a tone, hears it, changes a
# voice, and the pen's player and microphone take its bytes).
sh -n "$b/dicpen" && echo "syntax ok: dicpen"
for f in "$b"/*.sh; do sh -n "$f" && echo "syntax ok: ${f##*/}" || { echo "BAD SYNTAX: ${f##*/}"; exit 1; }; done
hdr=$(head -c 4 "$b/libqthook.so" | od -An -tx1 | tr -d ' \n')
[ "$hdr" = 7f454c46 ] && echo "ELF ok: libqthook.so ($(wc -c <"$b/libqthook.so" | tr -d ' ') bytes)" || { echo "BAD ELF: libqthook.so $hdr"; exit 1; }
for bin in pentools sharehttpd; do
  hdr=$(head -c 20 "$b/$bin" | od -An -tx1 | tr -d ' \n')
  [ "$hdr" = 7f454c460201010000000000000000000200b700 ] && echo "ELF ok: $bin ($(wc -c <"$b/$bin" | tr -d ' ') bytes, aarch64)" || { echo "BAD ELF: $bin $hdr"; exit 1; }
done
for a in castle-bg.png wifi.png; do
  [ -s "/userdata/vibewand/assets/$a" ] || { echo "MISSING /userdata/vibewand/assets/$a (apply launcher-2 first)"; exit 1; }
done
echo "assets present: castle-bg.png wifi.png"
n=0
for q in "$b"/*.qml; do
  [ -s "$q" ] || { echo "MISSING $q"; exit 1; }
  n=$((n + 1))
done
echo "$n qml pages staged"

# The recorder, from RAM.
w=/tmp/pen-batch-ram; rm -rf "$w"; mkdir -p "$w"
rec() { WORK="$w/work" REC_DIR="$w/rec" UNIFIED="$b" SHAREHTTPD="$b/sharehttpd" SHARE_PAGE="$b/share-index.html" SHARE_IDLE=5 sh "$b/recorder_once.sh" "$@"; }
rec rec-start | grep -q '"rec":true' || { echo "the helper did not start a recording"; rm -rf "$w"; exit 1; }
sleep 3
rec rec-state | grep -q '"rec":true' || { echo "the recording died within three seconds"; rm -rf "$w"; exit 1; }
rec rec-stop | grep -q '"ok":true' || { echo "the recording was not kept"; rm -rf "$w"; exit 1; }
echo "records on the pen: $(ls -l "$w"/rec/*.mp3 | awk '{print $5 " bytes in three seconds"}')"
"$b/sharehttpd" 127.0.0.1 18799 123456 "$w/rec" "$b/share-index.html" 30 >/dev/null 2>&1 </dev/null &
sp=$!
sleep 1
code=$(curl -4 -s -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:18799/123456/api/list)
kill $sp 2>/dev/null
[ "$code" = 200 ] && echo "sharehttpd answers on 127.0.0.1:18799: $code" || { echo "sharehttpd did not answer: $code"; rm -rf "$w"; exit 1; }
on=$(rec rec-share-on)
case "$on" in
  *'"on":true'*)
    url=$(printf '%s' "$on" | sed 's/.*"url":"\([^"]*\)".*/\1/')
    code=$(curl -4 -s -m 3 -o /dev/null -w '%{http_code}' "${url}api/file/$(ls "$w"/rec | grep 'mp3$' | sed 's/\.mp3$//')")
    rec rec-share-off >/dev/null
    [ "$code" = 200 ] && echo "sharehttpd serves the recording on $url: $code" || { echo "sharehttpd on the Wi-Fi address answered $code"; rm -rf "$w"; exit 1; }
    ;;
  *) echo "no Wi-Fi address tonight, the loopback check stands: $on" ;;
esac
rm -rf "$w"

# The engine, from RAM, exactly as it will run from flash: it starts, makes a
# tone, hears its own tone, changes a voice, and the pen's player takes its bytes.
h=$("$b/pentools" health) && echo "pentools starts: $h" || { echo "pentools does not start (exit $?)"; exit 1; }
case "$h" in *'"ok":true'*) ;; *) echo "pentools health said: $h"; exit 1 ;; esac
n=$("$b/pentools" synth tone midi=45 dur=0.3 | wc -c | tr -d ' ')
[ "$n" -ge 9600 ] && echo "pentools makes a tone: $n bytes" || { echo "pentools synth gave $n bytes"; exit 1; }
f=$("$b/pentools" synth tone midi=45 dur=0.6 timbre=guitar | "$b/pentools" pitch echo=1 | sed -n '20p')
case "$f" in *'"note":"A2"'*) echo "pentools hears its own A2: $f" ;; *) echo "pentools does not hear A2: $f"; exit 1 ;; esac
v=$("$b/pentools" synth tone midi=69 dur=0.2 | "$b/pentools" fx 2 raw=1 | wc -c | tr -d ' ')
h=$("$b/pentools" synth tone midi=69 dur=0.2 | "$b/pentools" info)
case "$h" in *'"ok":true'*) echo "pentools reads a recording: $h" ;; *) echo "pentools info said: $h"; exit 1 ;; esac
m=$("$b/pentools" synth metro bpm=120 sig=4/4 max=0.5 pace=0 | "$b/pentools" scope echo=1 | tail -1)
case "$m" in *'"hit"'*) echo "pentools hears its own metronome: $(echo "$m" | cut -c1-70)..." ;; *) echo "pentools metro said: $m"; exit 1 ;; esac
[ "$v" -ge 12000 ] && [ "$v" -le 20000 ] && echo "pentools changes a voice: $v bytes (22400 of the 0.7 s tone, squeaky and 1.45 times shorter)" || { echo "pentools fx gave $v bytes"; exit 1; }
s=$("$b/pentools" synth tone midi=69 dur=0.2 | "$b/pentools" scope echo=1 | tail -1)
case "$s" in *'"b":['*) echo "pentools draws a scope: $(echo "$s" | cut -c1-60)..." ;; *) echo "pentools scope said: $s"; exit 1 ;; esac
if arecord -L >/dev/null 2>&1; then
  m=$(arecord -q -D default -f S16_LE -r 16000 -c 1 -t raw -d 1 2>/dev/null | "$b/pentools" pitch echo=1 | tail -1)
  case "$m" in *'"seq"'*) echo "microphone -> pentools: $(echo "$m" | cut -c1-80)..." ;; *) echo "arecord -t raw into pentools gave: $m"; exit 1 ;; esac
  "$b/pentools" synth tone midi=81 dur=0.15 vol=0.5 | aplay -q -D default -f S16_LE -r 16000 -c 1 -t raw && echo "aplay -t raw played a short tone" || { echo "aplay -t raw failed"; exit 1; }
else
  echo "no arecord on this machine: microphone and player not checked"
fi
