#!/bin/sh
# speak_once.sh "<text>" [lang] — say `text` on the pen and exit when the last
# sound has been played. Runs detached from the caller's stdio, so libqthook.so's
# popen() never waits on it. `lang` picks the voice: zh (the default), en, ja or
# fr; the pen's own voice below speaks Chinese only.
#
# The Chinese voice is the one chosen on the 音色 page (VoicesPage.qml,
# voices_once.sh): the speaker id saved in voice.json, while it has the plan's
# shape. SPEAK_VOICE=<speaker id> names it for this
# one call, as a sample does. SPEAK_PLAN_ONLY=1 never lets the pen's own voice
# stand in: a voice the owner is judging must be the one asked for, or nothing.
#
# The Ark Agent Plan's voice (doubao-seed-tts-2.0) says the whole text in one
# request, played by aplay as the sound arrives, when cloud.env holds the plan
# key and the service answers. It is asked for bare PCM, not WAV: aplay reads a
# WAV header from a pipe wrongly on the pen and plays it at a quarter of the
# speed (13.6 seconds of sound took 54.7). Otherwise the pen
# speaks itself through `vibewandd --tts-test` (the factory TTS server and
# aplay), sentence by sentence: the text is cut at sentence enders into pieces
# of at most 100 characters, so a 200-character answer is never lost. The
# cutting is done by sqlite3, which counts characters; the pen's own sed, cut
# and awk see bytes and cut Chinese text apart in the middle of a character.
set -u

VW_DIR=/userdata/vibewand
TTS_BIN="$VW_DIR/vibewandd"
CLOUD_ENV="${PEN_HUB_CLOUD_ENV:-$VW_DIR/cloud.env}"
VOICE_FILE="${PEN_VOICE_FILE:-$VW_DIR/voice.json}"
VOICES="${PEN_VOICES_FILE:-$VW_DIR/unified/voices.json}"
PLAN_TTS_URL="https://openspeech.bytedance.com/api/v3/plan/tts/unidirectional"
WORK=/tmp/vibewand-capture-once
PIDFILE="$WORK/speaking.pid"
SAY_PCM="$WORK/say.pcm"
SAY_TXT="$WORK/say.txt"
SAY_PIECES="$WORK/say_pieces.txt"
mkdir -p "$WORK" 2>/dev/null

[ -x "$TTS_BIN" ] || exit 0
text="${1:-}"
[ -n "$text" ] || exit 0
lang="${2:-zh}"
# plan_shape <id>: the plan names its 2.0 voices so (zh_female_..._uranus_bigtts;
# measured from the Mac on 2026-12-15: the model has 250 voices in 20
# languages). A name of any other shape never reaches the request.
plan_shape() {
    printf '%s' "$1" | grep -Eq '^zh_(female|male)_[a-z0-9]+_uranus_bigtts$'
}

# The Chinese voice: the one chosen on the 音色 page when it has the plan's
# shape, else the one voices.json names as its default, else the voice the pen
# had before there was a page to choose on.
chosen="${SPEAK_VOICE:-}"
[ -n "$chosen" ] || chosen="$(sed -n 's/.*"speaker"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$VOICE_FILE" 2>/dev/null | head -1)"
if ! plan_shape "$chosen"; then
    chosen="$(sed -n 's/.*"default":[[:space:]]*"\([^"]*\)".*/\1/p' "$VOICES" 2>/dev/null | head -1)"
fi
case "$lang" in
    en) speaker="en_female_allison_uranus_bigtts" ;;
    ja) speaker="ja_female_minimi_uranus_bigtts" ;;
    fr) speaker="fr_female_fr_f47_uranus_bigtts" ;;
    *) if plan_shape "$chosen"; then speaker="$chosen"; else speaker="zh_female_gaolengyujie_uranus_bigtts"; fi ;;
esac

ARK_PLAN_API_KEY=""
[ -r "$CLOUD_ENV" ] && . "$CLOUD_ENV"
cloud=1
[ -n "$ARK_PLAN_API_KEY" ] || cloud=0

echo $$ >"$PIDFILE"
if [ "${SPEAK_PLAN_ONLY:-0}" = "1" ]; then
    # A sample leaves its file of sound: the page's helper (voices_once.sh)
    # reads it to tell whether the plan answered, after this script is gone.
    trap 'rm -f "$PIDFILE" "$SAY_TXT" "$SAY_PIECES" "$WORK/tts_req.json"' EXIT INT TERM HUP
else
    trap 'rm -f "$PIDFILE" "$SAY_PCM" "$SAY_TXT" "$SAY_PIECES" "$WORK/tts_req.json"' EXIT INT TERM HUP
fi

# plan_says <text>: the plan's voice, played as it arrives; true when the
# service sent sound. What it sent passes through $SAY_PCM on the way.
plan_says() {
    rm -f "$SAY_PCM" "$WORK/tts_req.json"
    esc=$(printf '%s' "$1" | sed "s/'/''/g")
    sqlite3 :memory: "select json_object('req_params', json_object('text', '$esc', 'speaker', '$speaker', 'audio_params', json_object('format', 'pcm', 'sample_rate', 16000, 'channel', 1, 'bits', 16)))" >"$WORK/tts_req.json" 2>/dev/null
    curl -4 -sN --connect-timeout 4 -m 180 -X POST "$PLAN_TTS_URL" \
        -H "X-Api-Key: $ARK_PLAN_API_KEY" -H "X-Api-Resource-Id: seed-tts-2.0" -H "Content-Type: application/json" \
        --data-binary @"$WORK/tts_req.json" 2>/dev/null \
        | sed -n 's/.*"data":"\([^"]*\)".*/\1/p' \
        | tr -d '\n' \
        | base64 -d \
        | tee "$SAY_PCM" \
        | aplay -q -D default -t raw -f S16_LE -r 16000 -c 1 >/dev/null 2>&1
    [ -s "$SAY_PCM" ]
}

if [ "$cloud" = 1 ] && plan_says "$text"; then
    exit 0
fi
# A sample is the plan's voice or nothing: the pen's own sounds the same for
# every voice on the page.
[ "${SPEAK_PLAN_ONLY:-0}" = "1" ] && exit 0
[ "$cloud" = 1 ] && sleep 0.3
if [ "$lang" != "zh" ]; then
    # The pen's own voice has Chinese only; the text stays on the screen.
    exit 0
fi

# One piece per sentence ender (。！？；!?; and newline); a sentence longer
# than 100 characters is cut at its first comma past the 60th, else at 100.
printf '%s' "$text" >"$SAY_TXT"
sqlite3 :memory: "with recursive
    t(s) as (select replace(replace(replace(replace(replace(replace(replace(replace(readfile('$SAY_TXT'), char(13), ''), '。', char(10)), '！', char(10)), '？', char(10)), '；', char(10)), '!', char(10)), '?', char(10)), ';', char(10)) || char(10)),
    lines(rest, line) as (select s, '' from t union all select substr(rest, instr(rest, char(10)) + 1), substr(rest, 1, instr(rest, char(10)) - 1) from lines where rest <> ''),
    pieces(rest, piece) as (
        select trim(line, ' ' || char(9)), '' from lines where trim(line, ' ' || char(9)) <> ''
        union all
        select case when length(rest) > 100 then substr(rest, (case when instr(substr(rest, 61), '，') > 0 then 60 + instr(substr(rest, 61), '，') else 100 end) + 1) else '' end,
               case when length(rest) > 100 then substr(rest, 1, (case when instr(substr(rest, 61), '，') > 0 then 60 + instr(substr(rest, 61), '，') else 100 end)) else rest end
        from pieces where rest <> '')
    select piece from pieces where piece <> ''" >"$SAY_PIECES" 2>/dev/null

while IFS= read -r piece || [ -n "$piece" ]; do
    [ -n "$piece" ] || continue
    "$TTS_BIN" --tts-test "$piece" >/dev/null 2>&1 </dev/null
    sleep 0.15
done <"$SAY_PIECES"
