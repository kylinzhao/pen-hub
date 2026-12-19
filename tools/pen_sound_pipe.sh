#!/bin/bash
# tools/pen_sound_pipe.sh OUT_DIR [take-only | play] [aplay's own words] — how
# long a sound takes from the engine's clock to the pen's microphone
# (docs/research/plays/games.md, P2).
#
# The pen's volume must be above zero: at 0 % the relay never opens the codec
# and nothing reaches the speaker or the microphone. Put the pen on a table.
# With `take-only` nothing is played: only the take and the clock lines come
# back, to see that the plumbing works at any volume. The third argument is
# given to aplay as it is, to measure what its buffers cost:
#   tools/pen_sound_pipe.sh OUT play "--buffer-time=60000 --period-time=15000"
#
# pen-unified/pengame and a score of one click a beat (100 BPM, sixteen beats)
# go to the pen's RAM. The microphone records at 16 kHz in periods of 64 frames;
# a watcher notes the capture's hardware position against the wall clock and
# each state the engine writes; the engine plays the score with latency=0 into
# aplay. What comes back, for scripts/analyze_soundpipe.py:
#   mic.raw     the take
#   watch.log   rate N | hw FRAMES WALL_S | st SEQ T W
#   state.json  the engine's last state
#   score.json  the score
# Nothing under /userdata is touched. The take comes back in 32 KB pieces over
# the cable, as tools/ui_preview/render_pen.sh brings a picture back.
set -uo pipefail

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
OUT="${1:?a directory for what comes back}"
MODE="${2:-play}"
EXTRA="${3:-}"
case "$EXTRA" in *[!A-Za-z0-9=.\ _-]*) echo "the third argument is aplay's words, not '$EXTRA'" >&2; exit 2 ;; esac
ENGINE="$ROOT/pen-unified/pengame/pengame"
R=/tmp/soundpipe
PIECE=32768

[ "$MODE" = take-only ] || [ -x "$ENGINE" ] || { echo "missing pen-unified/pengame" >&2; exit 3; }
mkdir -p "$OUT"
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }
quiet() { while pgrep -f '[p]latform-tools/adb -s' >/dev/null; do sleep 2; done; }

cat >"$OUT/score.json" <<'JSON'
{"v":1,"id":"soundpipe","kind":"lanes","name":"拍子","bpm":100,"bpb":4,"countin":0,"len":16,
 "notes":[[0,0.12,2,79,0.9,6,0],[1,0.12,2,72,0.6,6,0],[2,0.12,2,72,0.6,6,0],[3,0.12,2,72,0.6,6,0],
 [4,0.12,2,79,0.9,6,0],[5,0.12,2,72,0.6,6,0],[6,0.12,2,72,0.6,6,0],[7,0.12,2,72,0.6,6,0],
 [8,0.12,2,79,0.9,6,0],[9,0.12,2,72,0.6,6,0],[10,0.12,2,72,0.6,6,0],[11,0.12,2,72,0.6,6,0],
 [12,0.12,2,79,0.9,6,0],[13,0.12,2,72,0.6,6,0],[14,0.12,2,72,0.6,6,0],[15,0.12,2,72,0.6,6,0]],
 "phases":[[0,"play"],[16,"done"]]}
JSON
cat >"$OUT/watch.sh" <<'SH'
#!/bin/sh
# The capture's hardware position against the wall clock, and the engine's state.
trap '' HUP
D=/tmp/soundpipe
# The microphone is card 0's second capture device (plughw:0,1 behind "default").
S=/proc/asound/card0/pcm1c/sub0/status
P=/proc/asound/card0/pcm1c/sub0/hw_params
end=$(( $(date +%s) + ${1:-13} ))
said=0
last=""
while [ "$(date +%s)" -lt "$end" ]; do
    if [ "$said" = 0 ] && grep -q "^state: *RUNNING" "$S" 2>/dev/null; then
        r=$(sed -n 's/^rate: \([0-9]*\).*/\1/p' "$P" 2>/dev/null | head -1)
        t=$(sed -n 's/^trigger_time: *\([0-9.]*\).*/\1/p' "$S" 2>/dev/null | head -1)
        [ -n "$r" ] && { echo "rate $r"; echo "trigger $t $(date +%s.%N)"; said=1; }
    fi
    h1=$(sed -n 's/^hw_ptr *: \([0-9]*\).*/\1/p' "$S" 2>/dev/null | head -1)
    w=$(date +%s.%N)
    h2=$(sed -n 's/^hw_ptr *: \([0-9]*\).*/\1/p' "$S" 2>/dev/null | head -1)
    if [ -n "$h1" ] && [ -n "$h2" ] && [ "$h1" != 0 ]; then
        echo "hw $(( (h1 + h2) / 2 )) $w"
    fi
    s=$(sed -n 's/.*"seq":\([0-9]*\),"t":\([0-9.]*\),"w":\([0-9]*\).*/\1 \2 \3/p' "$D/state.json" 2>/dev/null | head -1)
    if [ -n "$s" ] && [ "$s" != "$last" ]; then
        echo "st $s"
        last="$s"
    fi
done
SH
cat >"$OUT/run.sh" <<'SH'
#!/bin/sh
# The take, the watcher, and (unless told to take only) the engine playing into aplay.
trap '' HUP
D=/tmp/soundpipe
vol=$(amixer sget MasterP | grep -m1 'Front Left:' | sed 's/.*\[\([0-9]*\)%\].*/\1/')
echo "volume ${vol}%"
if [ "$1" != take-only ] && [ "$vol" = 0 ]; then
    echo "the volume is 0: nothing will reach the speaker; raise it and run again"
    exit 4
fi
arecord -q -D default -f S16_LE -r 16000 -c 1 --period-size=64 -d 13 "$D/mic.raw" >/dev/null 2>&1 </dev/null &
AR=$!
sh "$D/watch.sh" 13 >"$D/watch.log" 2>&1 </dev/null &
WK=$!
# An early exit must not leave the microphone open.
trap 'kill $AR $WK 2>/dev/null' EXIT
sleep 1.5
if [ "$1" != take-only ]; then
    "$D/pengame" health || exit 5
    "$D/pengame" run "score=$D/score.json" latency=0 "o=$D/state.json" keys=adc grab=0 2>"$D/engine.err" \
      | aplay -q -D default -f S16_LE -r 16000 -c 1 $2
    echo "the engine ended with $?"
fi
wait $AR 2>/dev/null
kill $WK 2>/dev/null
wait $WK 2>/dev/null
trap '' EXIT
ls -la "$D" | awk '{print $5, $9}'
SH

quiet
sh_ "rm -rf $R; mkdir -p $R" >/dev/null
if [ "$MODE" != take-only ]; then
  quiet
  "$ADB" -s "$SERIAL" push "$ENGINE" "$R/pengame" </dev/null >/dev/null 2>&1 || { echo "push failed: pengame" >&2; exit 3; }
fi
for f in score.json watch.sh run.sh; do
  quiet
  "$ADB" -s "$SERIAL" push "$OUT/$f" "$R/$f" </dev/null >/dev/null 2>&1 || { echo "push failed: $f" >&2; exit 3; }
done
quiet
sh_ "chmod 755 $R/pengame $R/watch.sh $R/run.sh 2>/dev/null; sh $R/run.sh $MODE $EXTRA"
size=$(sh_ "wc -c < $R/mic.raw" | tr -d ' ')
case "$size" in ''|*[!0-9]*) echo "no take came back (size '$size')" >&2; exit 4 ;; esac
echo "the take: $size bytes"
for f in watch.log engine.err; do
  quiet
  "$ADB" -s "$SERIAL" pull "$R/$f" "$OUT/$f" </dev/null >/dev/null 2>&1
done
[ "$MODE" = take-only ] || { quiet; "$ADB" -s "$SERIAL" pull "$R/state.json" "$OUT/state.json" </dev/null >/dev/null 2>&1; }
pieces=$(( (size + PIECE - 1) / PIECE ))
: >"$OUT/mic.raw"
for ((i = 0; i < pieces; i++)); do
  quiet
  sh_ "dd if=$R/mic.raw bs=$PIECE skip=$i count=1 2>/dev/null > $R/part" >/dev/null
  "$ADB" -s "$SERIAL" pull "$R/part" "$OUT/part" </dev/null >/dev/null 2>&1 || { echo "pull of piece $i failed" >&2; exit 3; }
  cat "$OUT/part" >>"$OUT/mic.raw"
done
rm -f "$OUT/part" "$OUT/watch.sh" "$OUT/run.sh"
got=$(wc -c <"$OUT/mic.raw" | tr -d ' ')
[ "$got" = "$size" ] || { echo "the take came back as $got bytes of $size" >&2; exit 4; }
echo "saved $OUT: mic.raw $got bytes, $(grep -c '^hw' "$OUT/watch.log") clock lines, $(grep -c '^st' "$OUT/watch.log") state lines"
[ "$MODE" = take-only ] || echo "now: scripts/analyze_soundpipe.py $OUT"
