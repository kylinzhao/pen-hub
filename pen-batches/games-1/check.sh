# Runs on the pen with $b holding the staged files in RAM, flat: every file of
# the batch by its name, whatever folder it came from. Nothing reaches flash
# before this passes: the shell files parse under the pen's ash, the dispatcher
# hands the games' verbs to their helpers, the pages and the data are there, the
# home keeps six pages and its parts are on flash, the pictures are staged
# beside the ones the home already draws with, the engine answers and runs a
# score to its end on this pen without a sound (fast, its presses from a file),
# and the rhythm helper answers from RAM.
for f in games_once.sh sums_once.sh recite_once.sh dict_once.sh pen_cmd.sh; do
  sh -n "$b/$f" 2>/dev/null || { echo "$f does not parse under this sh"; exit 1; }
done
chmod 755 "$b/pengame" "$b/games_once.sh" "$b/sums_once.sh" "$b/recite_once.sh"
grep -q 'game-\*) exec "$UNIFIED/games_once.sh" "$verb" ;;' "$b/pen_cmd.sh" || { echo "the dispatcher does not hand game-* to the helper"; exit 1; }
for v in 'sums-\*) exec "$UNIFIED/sums_once.sh"' 'recite-\*) exec "$UNIFIED/recite_once.sh"' 'cards-\*) exec "$UNIFIED/dict_once.sh"'; do
  grep -q "$v" "$b/pen_cmd.sh" || { echo "the dispatcher does not hand a voice verb to its helper: $v"; exit 1; }
done
for f in KeyMenu.qml GameKit.js VoiceKit.js CopycatPage.qml LanesPage.qml DancingLinePage.qml MentalSumsPage.qml \
         WordCardsPage.qml PoemChainPage.qml IdiomChainPage.qml index.json poems.json idioms.json pinyin.json \
         CastleHome.qml; do
  [ -s "$b/$f" ] || { echo "MISSING in the batch: $f"; exit 1; }
done
scores=$(ls "$b"/*.json 2>/dev/null | wc -l)
[ "$scores" -ge 24 ] || { echo "only $scores JSON files staged: the scores are missing"; exit 1; }
echo "staged CastleHome.qml: $(sha256sum "$b/CastleHome.qml" | cut -c1-16), $(wc -c <"$b/CastleHome.qml" | tr -d ' ') bytes"
grep -q 'readonly property int pageCount: 6' "$b/CastleHome.qml" || { echo "the staged home has not six pages"; exit 1; }
for p in HomeTile.qml SpellLook.js; do
  [ -s "/userdata/vibewand/unified/$p" ] || { echo "MISSING on flash: /userdata/vibewand/unified/$p, a part of the home (apply home-1 first)"; exit 1; }
done
staged=0
for k in copycat lanes line sums cards poem idiom; do
  for f in sig-$k.png label-$k.png glow-$k.png; do
    [ -s "$b/$f" ] || { echo "MISSING in the batch: $f, a picture of the home"; exit 1; }
    staged=$((staged + 1))
  done
done
for f in title-4.png title-5.png; do
  [ -s "$b/$f" ] || { echo "MISSING in the batch: $f, a name of a page"; exit 1; }
  staged=$((staged + 1))
done
missing=0
for f in frame.png light.png med-46.png med-36.png med-46-lit.png med-36-lit.png plate-tall.png plate-wide.png \
         plate-tall-lit.png plate-wide-lit.png halo-44.png halo-54.png sig-wifi.png title-0.png title-1.png title-2.png title-3.png \
         sig-dict.png sig-chat.png sig-record.png sig-translate.png sig-memo.png sig-capture.png \
         sig-words.png sig-dictation.png sig-history.png sig-settings.png \
         sig-tuner.png sig-octave.png sig-voicefx.png sig-radio.png \
         label-dict.png label-chat.png label-record.png label-translate.png label-memo.png label-capture.png \
         label-words.png label-dictation.png label-history.png label-settings.png \
         label-tuner.png label-octave.png label-voicefx.png label-radio.png \
         glow-dict.png glow-chat.png glow-record.png glow-translate.png glow-memo.png glow-capture.png \
         glow-words.png glow-dictation.png glow-history.png glow-settings.png \
         glow-tuner.png glow-octave.png glow-voicefx.png glow-radio.png; do
  [ -s "/userdata/vibewand/assets/home/$f" ] || { echo "MISSING on flash: /userdata/vibewand/assets/home/$f, a picture of the home"; missing=1; }
done
[ "$missing" = 0 ] || exit 1
[ -s /userdata/vibewand/assets/boot-chime.mp3 ] || { echo "MISSING on flash: /userdata/vibewand/assets/boot-chime.mp3, the melody"; exit 1; }
echo "the home's other pictures and its melody are on flash; $staged pictures are staged"
p=$(mktemp -d /tmp/games-check.XXXXXX)
mkdir -p "$p/unified/games/scores" "$p/work"
# The engine beside its scores, as the helper will look for them: one of each.
# A 节奏大师 score by its name: the index holds the word "kind":"lanes" too.
first=$(ls "$b"/lanes-*.json 2>/dev/null | head -1)
first=$(basename "$first")
case "$first" in lanes-*.json) ;; *) echo "no lanes score among the staged files"; exit 1 ;; esac
cp "$b/pengame" "$p/unified/pengame"
cp "$b/$first" "$p/unified/games/scores/$first"
health=$("$p/unified/pengame" health 2>&1 </dev/null)
case "$health" in *'"ok":true'*) echo "the engine runs on this pen: $health" ;; *) echo "the engine does not answer: $health"; rm -rf "$p"; exit 1 ;; esac
# The keys' channel as a file that never leaves its rest: no press, no sound device.
i=0
while [ "$i" -le 60000 ]; do
  echo "$i 1022"
  i=$((i + 500))
done >"$p/rest.txt"
"$p/unified/pengame" run "score=$p/unified/games/scores/$first" "o=$p/state.json" "adc=$p/rest.txt" fast=1 >/dev/null 2>"$p/err"
rc=$?
state=$(cat "$p/state.json" 2>/dev/null)
[ "$rc" = 0 ] && echo "$state" | grep -q '"phase":"done",".*"ended":"ok"' || { echo "the engine did not play the score to its end (rc $rc): $(head -2 "$p/err") $(echo "$state" | cut -c1-120)"; rm -rf "$p"; exit 1; }
echo "the engine plays $first to its end on this pen with no press: $(echo "$state" | cut -c1-110) ... $(echo "$state" | sed 's/.*"perfect"/"perfect"/' | cut -c1-90)"
echo "{\"grade\":2}" >"$p/work/sums-open.in"
sums=$(UNIFIED="$b" WORK="$p/work" "$b/sums_once.sh" sums-open </dev/null 2>"$p/err2"); rc2=$?
[ "$rc2" = 0 ] && echo "$sums" | grep -q '"ok":true' || { echo "sums-open did not answer from RAM (rc $rc2): $(head -2 "$p/err2") $sums"; rm -rf "$p"; exit 1; }
echo "the sums helper answers from RAM: $(echo "$sums" | cut -c1-110)"
echo "{\"get\":[\"latency\",\"best:lanes-auldlangsyne-easy\"]}" >"$p/work/game-db.in"
answer=$(GAME="$p/unified/pengame" GAMES_DB="$p/games.db" WORK="$p/work" "$b/games_once.sh" game-db </dev/null 2>"$p/err"); rc=$?
err=$(head -3 "$p/err" 2>/dev/null)
[ "$rc" = 0 ] && echo "$answer" | grep -q '"ok":true' || { echo "game-db did not answer from RAM (rc $rc): $err $answer"; rm -rf "$p"; exit 1; }
echo "the rhythm helper answers from RAM: $(echo "$answer" | cut -c1-120)"
rm -rf "$p"
echo "staged pengame: $(sha256sum "$b/pengame" | cut -c1-16) $(wc -c <"$b/pengame" | tr -d ' ') bytes; on flash: $(sha256sum /userdata/vibewand/unified/pengame 2>/dev/null | cut -c1-16)"
echo "staged pen_cmd.sh: $(sha256sum "$b/pen_cmd.sh" | cut -c1-16); on flash: $(sha256sum /userdata/vibewand/unified/pen_cmd.sh 2>/dev/null | cut -c1-16)"
