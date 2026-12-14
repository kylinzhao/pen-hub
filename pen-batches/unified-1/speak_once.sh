#!/bin/sh
# speak_once.sh "<text>" — say `text` on the pen, sentence by sentence, and exit
# when the last sound has been played. Runs detached from the caller's stdio, so
# libqthook.so's popen() never waits on it.
#
# The pen's offline voice is reached with `vibewandd --tts-test`, which
# synthesizes through the factory TTS server and plays with aplay. Long text is
# cut at sentence enders into pieces of at most 100 characters, and the pieces
# are played one after another, so a 200-character answer is never lost.
set -u

VW_DIR=/userdata/vibewand
TTS_BIN="$VW_DIR/vibewandd"
WORK=/tmp/vibewand-capture-once
PIDFILE="$WORK/speaking.pid"
mkdir -p "$WORK" 2>/dev/null

[ -x "$TTS_BIN" ] || exit 0
text="${1:-}"
[ -n "$text" ] || exit 0

echo $$ >"$PIDFILE"
trap 'rm -f "$PIDFILE"' EXIT INT TERM HUP

# One piece per sentence ender (。！？；!?; and newline); a piece with no ender
# is cut at a comma past 100 characters, else kept whole.
printf '%s' "$text" | sed 's/[。！？；!?;]/&\n/g' >"$WORK/say.txt"

while IFS= read -r line || [ -n "$line" ]; do
    [ -n "$line" ] || continue
    rest="$line"
    while [ -n "$rest" ]; do
        kill -0 "$$" 2>/dev/null || exit 0
        piece="$rest"
        if [ "${#piece}" -gt 100 ]; then
            piece=$(printf '%s' "$rest" | cut -c1-100)
            cut_at=$(printf '%s' "$piece" | sed 's/.*[，,、]/\n&/;' | tail -1)
            if [ "${#cut_at}" -lt "${#piece}" ] && [ "${#cut_at}" -gt 20 ]; then
                piece=$(printf '%s' "$rest" | cut -c1-"$((${#piece} - ${#cut_at}))")
            fi
        fi
        rest=$(printf '%s' "$rest" | cut -c"$((${#piece} + 1))-" 2>/dev/null)
        [ -n "$piece" ] || continue
        "$TTS_BIN" --tts-test "$piece" >/dev/null 2>&1 </dev/null
        sleep 0.15
    done
done <"$WORK/say.txt"
rm -f "$WORK/say.txt"
