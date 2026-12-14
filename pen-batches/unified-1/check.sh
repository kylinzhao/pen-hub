# Runs on the pen with $b holding the staged files in RAM. Nothing reaches flash
# before all of this passes: the syntax of every script, the binaries, the
# castle assets, the recorder (a three-second recording made by its helper from
# RAM, and the share server answering from RAM on the loopback and on the pen's
# Wi-Fi address), and the engine (it starts, makes a tone, hears it, changes a
# voice, and the pen's player and microphone take its bytes).
[ ! -f "$b/dicpen" ] || { sh -n "$b/dicpen" && echo "syntax ok: dicpen"; }
for f in "$b"/*.sh; do sh -n "$f" && echo "syntax ok: ${f##*/}" || { echo "BAD SYNTAX: ${f##*/}"; exit 1; }; done
for lib in "$b"/*.so; do
  hdr=$(head -c 4 "$lib" | od -An -tx1 | tr -d ' \n')
  [ "$hdr" = 7f454c46 ] && echo "ELF ok: ${lib##*/} ($(wc -c <"$lib" | tr -d ' ') bytes)" || { echo "BAD ELF: ${lib##*/} $hdr"; exit 1; }
done
for bin in pentools sharehttpd; do
  [ -f "$b/$bin" ] || continue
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

w=/tmp/pen-batch-ram; rm -rf "$w"; mkdir -p "$w"

# The recorder, from RAM, when the batch carries it.
if [ -f "$b/recorder_once.sh" ]; then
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
fi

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

# The plays' helpers, from RAM, with the microphone and the speaker. They end
# arecord and aplay by name, so the pen must be quiet: nothing else sounds.
if ls "$b"/*_once.sh >/dev/null 2>&1 && arecord -L >/dev/null 2>&1; then
  rm -rf "$w"; mkdir -p "$w/work"
  play() { WORK="$w/work" PENT="$b/pentools" sh "$b/$1" "$2"; }
  if [ -f "$b/tuner_once.sh" ]; then
    printf '%s\n' '{"mode":"guitar","tuning":"std","a4":440}' >"$w/work/tuner-start.in"
    a=$(play tuner_once.sh tuner-start)
    case "$a" in *'"ok":true'*) echo "the tuner's meter starts: $a" ;; *) echo "the tuner's meter did not start: $a"; exit 1 ;; esac
    sleep 0.3
    a=$(head -c 80 "$w/work/tuner.json" 2>/dev/null)
    case "$a" in *'"seq"'*) echo "the tuner's meter writes frames: $a..." ;; *) echo "the tuner's meter wrote no frame: $a"; play tuner_once.sh tuner-stop >/dev/null; exit 1 ;; esac
    a=$(play tuner_once.sh tuner-stop)
    case "$a" in *'"ok":true'*) echo "the tuner stops: $a" ;; *) echo "the tuner did not stop: $a"; exit 1 ;; esac
    printf '%s\n' '{"note":"A2","dur":1,"a4":440}' >"$w/work/tuner-tone.in"
    a=$(play tuner_once.sh tuner-tone)
    case "$a" in *'"ok":true'*) echo "the tuner's reference tone sounds: $a" ;; *) echo "tuner-tone said: $a"; exit 1 ;; esac
    sleep 1.2
    play tuner_once.sh tuner-stop >/dev/null
  fi
  if [ -f "$b/voicefx_once.sh" ]; then
    printf '%s\n' '2' >"$w/work/vfx-start.in"
    a=$(play voicefx_once.sh vfx-start)
    case "$a" in *'"state":"recording"'*) echo "the voice changer records: $a" ;; *) echo "the voice changer did not record: $a"; exit 1 ;; esac
    sleep 0.4
    "$b/pentools" synth tone midi=69 dur=1.2 vol=0.5 | aplay -q -D default -f S16_LE -r 16000 -c 1 -t raw
    a=$(play voicefx_once.sh vfx-stop)
    case "$a" in *'"ok":true'*) echo "the voice changer keeps the take: $a" ;; *) echo "vfx-stop said: $a"; play voicefx_once.sh vfx-cleanup >/dev/null; exit 1 ;; esac
    if [ -s "$w/work/vfx/rec.wav" ]; then
      l=$("$b/pentools" level tail_ms=1500 <"$w/work/vfx/rec.wav" 2>/dev/null | sed -n 's/.*"level":\([0-9.]*\).*/\1/p')
      echo "the microphone heard the speaker in the take: level $l of full scale"
    fi
    a=$(play voicefx_once.sh vfx-cleanup)
    case "$a" in *'"ok":true'*) echo "the voice changer cleans up: $a" ;; *) echo "vfx-cleanup said: $a"; exit 1 ;; esac
  fi
  if [ -f "$b/octave_once.sh" ]; then
    mkdir -p "$w/db"
    oplay() { WORK="$w/work" OCTAVE_DB="$w/db/octave.db" sh "$b/octave_once.sh" "$1"; }
    printf '%s\n' '{"tool":"metro","bpm":120}' >"$w/work/octave-start.in"
    a=$(oplay octave-start)
    case "$a" in *'"ok":true'*) echo "the metronome starts: $a" ;; *) echo "octave-start metro said: $a"; exit 1 ;; esac
    n=0
    while [ ! -s "$w/work/octave-metro.json" ] && [ "$n" -lt 40 ]; do sleep 0.1; n=$((n + 1)); done
    a=$(head -c 70 "$w/work/octave-metro.json" 2>/dev/null)
    case "$a" in *'"beat"'*) echo "the metronome beats: $a..." ;; *) echo "the metronome wrote no beat: $a"; oplay octave-stop >/dev/null; exit 1 ;; esac
    a=$(oplay octave-stop)
    case "$a" in *'"ok":true'*) echo "the metronome stops: $a" ;; *) echo "octave-stop said: $a"; exit 1 ;; esac
    printf '%s\n' '{"set":{"home_last":"beat"}}' >"$w/work/octave-db.in"
    a=$(oplay octave-db)
    case "$a" in *'"ok":true'*) ;; *) echo "octave-db set said: $a"; exit 1 ;; esac
    printf '%s\n' '{"get":["home_last"]}' >"$w/work/octave-db.in"
    a=$(oplay octave-db)
    case "$a" in *'"home_last":"beat"'*) echo "the toolbox keeps a setting: $a" ;; *) echo "octave-db get said: $a"; exit 1 ;; esac
  fi
  if [ -f "$b/radio_once.sh" ]; then
    if ping -c 1 -W 2 ngcdn001.cnr.cn >/dev/null 2>&1; then
      # One station of each kind: the national one, a transport stream without
      # clock references that the engine takes apart, and a Shanghai one, bare AAC.
      rplay() { WORK="$w/work" RADIO_DATA="$b" sh "$b/radio_once.sh" "$1" "${2:-}"; }
      for st in nat-01 sh-04; do
        r_ok=0
        for try in 1 2; do
          a=$(rplay radio-start "$st")
          case "$a" in *'"ok":true'*) ;; *) echo "radio-start $st said: $a"; exit 1 ;; esac
          n=0
          while [ "$n" -lt 150 ]; do
            a=$(sed -n 's/.*"phase":"\([a-z]*\)".*/\1/p' "$w/work/radio-state.json" 2>/dev/null)
            [ "$a" = playing ] && break
            [ "$a" = failed ] && break
            sleep 0.1; n=$((n + 1))
          done
          echo "the radio ($st) is $a after $n tenths of a second: $(head -c 100 "$w/work/radio-state.json")"
          [ "$a" = playing ] && { r_ok=1; break; }
          a=$(rplay radio-stop)
          sleep 2
        done
        a=$(rplay radio-stop)
        case "$a" in *'"ok":true'*) ;; *) echo "radio-stop said: $a"; exit 1 ;; esac
        [ "$r_ok" -eq 1 ] && echo "the radio plays $st on the pen and stops" || { echo "the radio did not play $st twice"; exit 1; }
        sleep 1
      done
    else
      echo "no network tonight: the radio not checked"
    fi
  fi
  sleep 0.5
  n=$(ps -ef | grep -E "[a]record|[a]play|[p]entools|[g]st-launch|radio_[a-z]+[.]sh" | grep -v "grep" | wc -l | tr -d ' ')
  if [ "$n" -eq 0 ]; then echo "nothing of the plays is left running"; else
    echo "$n of the recorder, the player, the engine or the radio are left running:"; ps -ef | grep -E "[a]record|[a]play|[p]entools|[g]st-launch|radio_[a-z]+[.]sh" | cut -c1-120
    rm -rf "$w"; exit 1
  fi
  rm -rf "$w"
fi
