#!/bin/sh
# voices_once.sh <voices|voices-pick> — the Chinese voice the pen speaks with.
#
#   voices       {"ok":true,"current":"<speaker id>","voices":[{"id","name","sex"},...]}
#                from voices.json beside this script: the voices of the plan's
#                2.0 model that the 音色 page offers, and the one in use.
#   voices-pick  the body is a speaker id of voices.json. It becomes the pen's
#                voice (voice.json, which speak_once.sh reads) and a sample is
#                played in it by the plan's voice alone: the pen's own voice
#                must not stand in for a voice the owner is judging.
#                {"ok":true,"current":"<id>","heard":true|false}: heard is false
#                when no sound came, as with no network. The choice is kept
#                then all the same.
#                {"ok":false,"error":"unknown_voice"} for any other body, and
#                nothing is changed.
#
# The hook serves one request at a time (qt_load_hook.c), so the sample is
# played by a script of its own and this one answers as soon as the plan has
# sent its first sound. A connection that has not produced any in six seconds
# is given up and the sample is asked for once more on a new one; heard is
# false when neither did.
set -u

VW_DIR=/userdata/vibewand
UNIFIED="$(cd "$(dirname "$0")" && pwd)"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
VOICES="${PEN_VOICES_FILE:-$UNIFIED/voices.json}"
VOICE_FILE="${PEN_VOICE_FILE:-$VW_DIR/voice.json}"
# What speak_once.sh plays, and where it writes what the plan sends.
SPEAK="${SPEAK_HELPER:-$UNIFIED/speak_once.sh}"
SAY_PCM="${PEN_SPEAK_WORK:-/tmp/vibewand-capture-once}/say.pcm"
SAMPLE="你好呀，这是我的声音，选我陪你读书好不好？"
# How long a sample is waited for, in tenths of a second.
WAITS="${PEN_VOICE_WAITS:-50}"
# The shape of every voice the plan names: a letter outside it cannot reach
# the request or the query below.
SHAPE='^zh_(female|male)_[a-z0-9]+_uranus_bigtts$'

# in_shape <id>
in_shape() {
    printf '%s' "$1" | grep -Eq "$SHAPE"
}

# known <id>: one of voices.json, in the plan's shape.
known() {
    in_shape "$1" || return 1
    [ -r "$VOICES" ] || return 1
    [ "$(sqlite3 :memory: "select count(*) from json_each(cast(readfile('$VOICES') as text), '\$.voices') where json_extract(value, '\$.id') = '$1'" 2>/dev/null)" = "1" ]
}

# The voice in use: the saved one when it has the plan's shape, else the one
# voices.json names as the default.
current() {
    saved="$(sed -n 's/.*"speaker"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$VOICE_FILE" 2>/dev/null | head -1)"
    if in_shape "$saved"; then
        printf '%s' "$saved"
    else
        sed -n 's/.*"default":[[:space:]]*"\([^"]*\)".*/\1/p' "$VOICES" 2>/dev/null | head -1
    fi
}

verb="${1:-voices}"
case "$verb" in
    voices)
        [ -r "$VOICES" ] || { printf '{"ok":false,"error":"no_voices"}\n'; exit 0; }
        cur="$(current)"
        in_shape "$cur" || cur=""
        sqlite3 :memory: "select json_object('ok', json('true'), 'current', '$cur',
            'voices', json_group_array(json_object('id', json_extract(j.value, '\$.id'),
                'name', json_extract(j.value, '\$.name'), 'sex', json_extract(j.value, '\$.sex'))))
            from json_each(cast(readfile('$VOICES') as text), '\$.voices') j" 2>/dev/null \
            || printf '{"ok":false,"error":"no_voices"}\n'
        ;;
    voices-pick)
        [ -s "$WORK/voices-pick.in" ] || { printf '{"ok":false,"error":"unknown_voice"}\n'; exit 0; }
        want="$(head -c 120 "$WORK/voices-pick.in" | tr -d '\r\n')"
        known "$want" || { printf '{"ok":false,"error":"unknown_voice"}\n'; exit 0; }
        mkdir -p "${VOICE_FILE%/*}" 2>/dev/null
        printf '{"speaker":"%s"}\n' "$want" >"$VOICE_FILE.tmp" 2>/dev/null \
            && mv -f "$VOICE_FILE.tmp" "$VOICE_FILE" \
            || { printf '{"ok":false,"error":"not_saved"}\n'; exit 0; }

        # The sample, by the plan's voice alone. What an earlier answer left in
        # the pen's mouth is stopped first, and its file of sound goes before
        # the new one is looked for.
        # sample: play the sample once; true when the plan sent sound.
        sample() {
            sh "$UNIFIED/stop_speech.sh" >/dev/null 2>&1
            rm -f "$SAY_PCM"
            SPEAK_VOICE="$want" SPEAK_PLAN_ONLY=1 "$SPEAK" "$SAMPLE" zh >/dev/null 2>&1 </dev/null &
            speaker_pid=$!
            # The script says whether the plan answered by the file it leaves: it
            # is looked at while the sample plays and once more after the script
            # is gone, so a sample too short to be seen in between is not missed.
            n=0
            while [ "$n" -lt "$WAITS" ]; do
                [ -s "$SAY_PCM" ] && return 0
                kill -0 "$speaker_pid" 2>/dev/null || break
                sleep 0.1
                n=$((n + 1))
            done
            [ -s "$SAY_PCM" ]
        }

        [ -x "$SPEAK" ] || { printf '{"ok":true,"current":"%s","heard":false}\n' "$want"; exit 0; }
        # The plan is reached on a new connection each time, and on the pen's
        # Wi-Fi a connection now and then stalls before its first byte (three
        # of thirteen samples on 2026-12-16; asked again, each answered in two
        # seconds): a sample that has not sounded within six seconds is asked
        # for once more.
        heard=0
        attempt=0
        while [ "$attempt" -lt 2 ]; do
            attempt=$((attempt + 1))
            if sample; then
                heard=1
                break
            fi
        done
        [ "$heard" = 1 ] || sh "$UNIFIED/stop_speech.sh" >/dev/null 2>&1
        printf '{"ok":true,"current":"%s","heard":%s}\n' "$want" "$([ "$heard" = 1 ] && echo true || echo false)"
        ;;
    *)
        printf '{"ok":false,"error":"unknown_verb"}\n'
        ;;
esac
