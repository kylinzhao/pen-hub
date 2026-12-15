#!/bin/sh
# hear_once.sh <wav> — what the Ark Agent Plan's recogniser heard in one WAV, on
# stdout; the caller has ARK_PLAN_API_KEY exported. Returns the ear's
# exit code: 0 heard, 4 nothing, 6 the plan refused (quota, key, request), 2 or 5
# the link. A link that stalls gets one new connection, since the pen's Wi-Fi
# does that now and then.
#
# The ear (arkasr.so) is a shared object whose constructor does the work, so it
# is entered as LD_PRELOAD on /bin/true with the WAV named in the environment:
# the pen's glibc 2.29 dies with a bus error when its loader is asked to run a
# shared object as the program.
set -u

UNIFIED="$(cd "$(dirname "$0")" && pwd)"

attempt=0
while :; do
    attempt=$((attempt + 1))
    ear=0
    LD_PRELOAD="$UNIFIED/arkasr.so" ARK_ASR_WAV="$1" /bin/true || ear=$?
    case "$ear" in
        2|5) [ "$attempt" -lt 2 ] && continue ;;
    esac
    break
done
exit "$ear"
