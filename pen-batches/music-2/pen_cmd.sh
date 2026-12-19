#!/bin/sh
# pen_cmd.sh <verb> — the one command libqthook.so runs for every request of our
# QML pages on 127.0.0.1:18791. A request body, when there is one, is already in
# /tmp/vibewand-pen-cmd/<verb>.in (a question as UTF-8 text, or an entry id).
#
#   health                          {"ok":true}
#   capture | replay | stop         capture_once.sh (识图朗读)
#   ask                             ask_once.sh with the typed question
#   voice-start | voice-ask | voice-memo   voice_once.sh (the pen's microphone)
#   voices | voices-pick            voices_once.sh (音色; the body of voices-pick is a speaker id)
#   tr-start | tr-stop                translate_once.sh (对话翻译; the body is "zh>en" or "en>zh")
#   rec-*                           recorder_once.sh (录音笔: start, stop, state, list, delete, share-on, share-off)
#   ap-on | ap-off | ap-state        hotspot_once.sh (the pen as a hotspot of its own)
#   game-start | game-stop | game-calib | game-db   games_once.sh (the games: a round of pengame, its calibration, the best results)
#   lib-*                           lib_once.sh (我的音乐: list, state, play, pause, resume, stop, seek, step, mode, add, delete, share-on, share-off)
#   stop-tts                        silence the pen
#   cards-book                      dict_once.sh (单词自测卡: the words of a word book)
#   recite-*                        recite_once.sh (古诗接句 and 成语接龙: hear, done, stop)
#   sums-*                          sums_once.sh (听算口算: open, hear, done, stop)
set -u

VW_DIR=/userdata/vibewand
# The helpers sit beside this script, wherever the wrapper installed them.
UNIFIED="$(cd "$(dirname "$0")" && pwd)"
WORK=/tmp/vibewand-pen-cmd
mkdir -p "$WORK" 2>/dev/null

verb="${1:-health}"

# Three starts take the microphone, and the pen's speaker is one: a song ends
# first (lib_stop.sh). This is before the case, so every branch below is as it
# was.
case "$verb" in
    voice-start|tr-start|rec-start)
        "$UNIFIED/lib_stop.sh"
        sleep 0.3
        ;;
esac

case "$verb" in
    health)
        printf '{"ok":true}\n'
        ;;
    capture|replay|stop)
        exec "$UNIFIED/capture_once.sh" "$verb"
        ;;
    ask)
        if [ -s "$WORK/ask.in" ]; then
            ASK_SPEAK=1 exec "$UNIFIED/ask_once.sh" "$(cat "$WORK/ask.in")"
        fi
        printf '{"ok":false,"text":"","searched":false,"error":"empty_question"}\n'
        ;;
    voice-start|voice-ask|voice-memo)
        # The microphone is one thing: a recording for the speech starts only
        # once what was playing has let go of the speaker.
        [ "$verb" != voice-start ] || { "$UNIFIED/radio_stop.sh" >/dev/null 2>&1; sleep 0.3; }
        exec "$UNIFIED/voice_once.sh" "$verb"
        ;;
    voices|voices-pick)
        exec "$UNIFIED/voices_once.sh" "$verb"
        ;;
    tr-start|tr-stop)
        [ "$verb" != tr-start ] || { "$UNIFIED/radio_stop.sh" >/dev/null 2>&1; sleep 0.3; }
        exec "$UNIFIED/translate_once.sh" "$verb"
        ;;
    rec-*)
        exec "$UNIFIED/recorder_once.sh" "$verb"
        ;;
    stop-tts)
        sh "$UNIFIED/stop_speech.sh"
        printf '{"ok":true}\n'
        ;;
    ap-*) exec "$UNIFIED/hotspot_once.sh" "$verb" ;;
    cards-*) exec "$UNIFIED/dict_once.sh" "$verb" ;;
    dict-*) exec "$UNIFIED/dict_once.sh" "$verb" ;;
    game-*) exec "$UNIFIED/games_once.sh" "$verb" ;;
    lib-*) exec "$UNIFIED/lib_once.sh" "$verb" ;;
    octave-*) exec "$UNIFIED/octave_once.sh" "$verb" ;;
    radio-*) exec "$UNIFIED/radio_once.sh" "$verb" ;;
    recite-*) exec "$UNIFIED/recite_once.sh" "$verb" ;;
    sums-*) exec "$UNIFIED/sums_once.sh" "$verb" ;;
    tuner-*) exec "$UNIFIED/tuner_once.sh" "$verb" ;;
    vfx-*) exec "$UNIFIED/voicefx_once.sh" "$verb" ;;
    *)
        printf '{"ok":false,"error":"unknown_verb"}\n'
        ;;
esac
