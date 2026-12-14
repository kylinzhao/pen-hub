# Runs on the pen with $b holding the staged files in RAM.
# Checks shell syntax, ELF magic of libqthook.so, and that the castle assets
# required by CastleHome.qml are already installed on the pen.
sh -n "$b/dicpen" && echo "syntax ok: dicpen"
sh -n "$b/capture_once.sh" && echo "syntax ok: capture_once.sh"
for f in ask_once.sh voice_once.sh speak_once.sh readaloud_once.sh pen_cmd.sh; do sh -n "$b/$f" && echo "syntax ok: $f"; done
hdr=$(head -c 4 "$b/libqthook.so" | od -An -tx1 | tr -d ' \n')
[ "$hdr" = "7f454c46" ] && echo "ELF header ok: libqthook.so ($(wc -c <"$b/libqthook.so" | tr -d ' ') bytes)" || { echo "BAD ELF header: $hdr"; exit 1; }
for a in castle-bg.png wifi.png; do
  [ -s "/userdata/vibewand/assets/$a" ] && echo "asset present on pen: $a" || { echo "MISSING /userdata/vibewand/assets/$a (apply launcher-2 first)"; exit 1; }
done
for q in "$b"/*.qml; do
  [ -s "$q" ] && echo "qml staged: ${q##*/} ($(wc -c <"$q" | tr -d ' ') bytes)" || { echo "MISSING $q"; exit 1; }
done
for f in "$b"/*.sh; do sh -n "$f" && echo "syntax ok: ${f##*/}"; done
# The engine, from RAM, exactly as it will run from flash: it starts, makes a
# tone, hears its own tone, changes a voice, and the pen's player takes its bytes.
hdr=$(head -c 20 "$b/pentools" | od -An -tx1 | tr -d ' \n')
[ "${hdr:0:16}" = "7f454c4602010100" ] && [ "${hdr:36:4}" = "b700" ] && echo "ELF header ok: pentools ($(wc -c <"$b/pentools" | tr -d ' ') bytes, aarch64)" || { echo "BAD ELF header: $hdr"; exit 1; }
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
