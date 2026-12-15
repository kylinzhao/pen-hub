#!/bin/sh
# radio_stop.sh — ends the radio and prints nothing: the watcher, the player,
# the feeder, its curl and the scope. pen_cmd.sh's voice-start runs it
# before it records. `radio_once.sh radio-stop` does the same and answers.
set -u

UNIFIED="$(cd "$(dirname "$0")" && pwd)"
. "$UNIFIED/radio_lib.sh"
r_init
r_halt
