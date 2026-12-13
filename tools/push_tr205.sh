#!/bin/bash
# push_tr205.sh — copy one local file onto the TR205 over Wi-Fi (a tftp get from
# the pen), because `adb push` is not trusted on this pen: bulk USB transfers
# wedge adbd.
#
#   push_tr205.sh <local_file> <remote_path> [mode]
#
# Requires tools/tr205_tftp_server.py running with base dir backups/.tftp on
# port 9069, and the pen reachable on Wi-Fi. Exits 0 only when the file on the
# pen has the same sha256 as the local file.
set -u

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
TFTP_DIR="/Users/zhaoliang/guazi/work/sogou-wand/backups/.tftp"
TFTP_PORT="${TFTP_PORT:-9069}"

LOCAL="$1"
REMOTE="$2"
MODE="${3:-}"
[ -f "$LOCAL" ] || { echo "no such local file: $LOCAL" >&2; exit 1; }

MAC_IP=$(ipconfig getifaddr en0 2>/dev/null)
[ -n "$MAC_IP" ] || { echo "cannot determine Mac IP" >&2; exit 2; }
# adb reads nothing from stdin, so this script is safe inside a `while read` loop
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }

# stage under a plain, collision-free name (the server rejects anything else)
STAGE="push_$(date +%s)_$$"
cp "$LOCAL" "$TFTP_DIR/$STAGE"

lhash=$(shasum -a 256 "$LOCAL" | cut -d' ' -f1)
out=$(sh_ "busybox tftp -g -r $STAGE -l $REMOTE.tmp -b 8192 $MAC_IP $TFTP_PORT; echo tftp-rc=\$?")
rm -f "$TFTP_DIR/$STAGE"

case "$out" in
  *"tftp-rc=0"*) ;;
  *)
    echo "tftp get failed for $REMOTE: $(printf '%s' "$out" | head -2 | tr '\n' ' ')" >&2
    sh_ "rm -f $REMOTE.tmp" >/dev/null
    exit 4
    ;;
esac

dhash=$(sh_ "sha256sum $REMOTE.tmp 2>/dev/null" | head -1 | cut -d' ' -f1)
if [ "$dhash" != "$lhash" ]; then
  echo "HASH MISMATCH for $REMOTE: local=$lhash pen=$dhash" >&2
  sh_ "rm -f $REMOTE.tmp" >/dev/null
  exit 3
fi
sh_ "mv $REMOTE.tmp $REMOTE; [ -n '$MODE' ] && chmod $MODE $REMOTE; sync" >/dev/null
echo "pushed $LOCAL -> $REMOTE ($(wc -c < "$LOCAL" | tr -d ' ') bytes, sha256 ok)"
