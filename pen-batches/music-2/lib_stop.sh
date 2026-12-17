#!/bin/sh
# lib_stop.sh — ends the player and prints nothing: the watcher, the decoder
# and the player. pen_cmd.sh's voice-start and tr-start run it before the
# microphone is taken (the pen's microphone and speaker do not overlap), as
# radio_stop.sh ends the radio. `lib_once.sh lib-stop` does the same and
# answers. A stop from here forgets the place: the next lib-play of the
# track starts at its head.
UNIFIED="$(cd "$(dirname "$0")" && pwd)"
"$UNIFIED/lib_once.sh" lib-stop >/dev/null 2>&1
