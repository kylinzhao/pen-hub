#!/bin/bash
# pen_batch.sh — put a batch of files on the TR205, checked at every step.
#
#   pen_batch.sh plan <batch>      what would be written, the backups, the rollback; no writes
#   pen_batch.sh check <batch>     pre-flight on the pen, in its RAM only
#   pen_batch.sh apply <batch>     back up, put, verify, run post.sh, verify again
#   pen_batch.sh rollback <batch>  put the backups back, remove what was new
#
# A batch is a directory under pen-batches/ with:
#   manifest   one line per file: <name in the batch dir> | <path on the pen> | <mode>
#   check.sh   optional: runs on the pen with $b set to the staged files in its RAM
#   post.sh    optional: runs on the pen after the files are in place
#   after-rollback.sh   optional: runs on the pen after a rollback
#
# Every write to the pen needs the operator's confirmation first (AGENTS.md):
# `plan` prints what to show them, `apply` does it.
#
# Bytes go over Wi-Fi: the pen pulls each file with curl from this Mac
# (python3 -m http.server on port 9073) and pushes backups to tools/pull_server.py
# (port 9072), because adb wedges on transfers over about 50 KB. Nothing in a
# real location is touched until every file has arrived in the pen's RAM with
# the right sha256. A file that exists on the pen is first copied to
# /userdata/vibewand/pen-hub-bak/<batch>/ on the pen and to $MAC_BACKUPS on the Mac.
set -u

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
HERE="$(cd "$(dirname "$0")" && pwd)"
BATCHES="${BATCHES:-$HERE/../pen-batches}"
SERVE="${SERVE:-/tmp/pen-lane/serve}"
PULL_DIR="${PULL_DIR:-/tmp/pen-lane/pull}"
MAC_BACKUPS="${MAC_BACKUPS:-/Users/zhaoliang/guazi/work/sogou-wand/pen-backups}"
PEN_BAK=/userdata/vibewand/pen-hub-bak
DONE="PEN-BATCH-DONE"
# The scratch directory is global because the EXIT trap runs outside the functions.
SCRATCH=""

log() { echo "[$(date '+%H:%M:%S')] $*"; }
die() { echo "$*" >&2; exit 1; }
# adb reads nothing from stdin, so this script is safe inside a `while read` loop.
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
backup_name() { echo "$1" | sed 's|^/||; s|/|__|g'; }

cmd="${1:-}"; name="${2:-}"
[ -n "$cmd" ] && [ -n "$name" ] || die "usage: pen_batch.sh plan|check|apply|rollback <batch>"
dir="$BATCHES/$name"
[ -f "$dir/manifest" ] || die "no manifest in $dir"
"$ADB" devices </dev/null | grep -qE "^${SERIAL}[[:space:]]+device" || die "the pen is not on adb"

IDX=(); LOCAL=(); REMOTE=(); MODE=()
while IFS='|' read -r local remote mode; do
  f="$dir/$(echo "$local" | tr -d ' ')"
  r="$(echo "$remote" | tr -d ' ')"
  m="$(echo "$mode" | tr -d ' ')"
  [ -f "$f" ] || die "the manifest names a file that is not in the batch: $local"
  IDX+=("${#IDX[@]}"); LOCAL+=("$f"); REMOTE+=("$r"); MODE+=("$m")
done < <(grep -vE '^(#|$)' "$dir/manifest")
[ "${#IDX[@]}" -gt 0 ] || die "the manifest is empty"
MAC_IP=$(ipconfig getifaddr en0 2>/dev/null) || true

# Pull the batch into the pen's RAM and check every file there.
stage() {
  [ -n "$MAC_IP" ] || die "cannot determine Mac IP"
  lsof -nP -iTCP:9073 -sTCP:LISTEN >/dev/null 2>&1 || die "nothing serves on 9073: python3 -m http.server 9073 --bind 0.0.0.0 --directory $SERVE"
  rm -rf "${SERVE:?}/${name:?}"; mkdir -p "$SERVE/$name"
  SCRATCH=$(mktemp -d -t pen_batch); trap 'rm -rf "$SCRATCH"' EXIT
  { echo "b=/tmp/pen-batch/$name; rm -rf \"\$b\"; mkdir -p \"\$b\" || exit 3"
    for i in "${IDX[@]}"; do
      echo "curl -4 -fsS -m 120 -o \"\$b/$(basename "${LOCAL[$i]}")\" http://$MAC_IP:9073/$name/$i || { echo \"FETCH-FAILED $i rc=\$?\"; exit 3; }"
    done
    for i in "${IDX[@]}"; do echo "echo \"$i \$(sha256sum \"\$b/$(basename "${LOCAL[$i]}")\" | cut -c1-64)\""; done
    echo "echo $DONE; exit"
  } >"$SCRATCH/stage.sh"
  for i in "${IDX[@]}"; do cp "${LOCAL[$i]}" "$SERVE/$name/$i"; done
  local out; out=$(sh_ "$(cat "$SCRATCH/stage.sh")")
  printf '%s\n' "$out" | grep -qx "$DONE" || { printf '%s\n' "$out"; die "the pen could not fetch the batch: nothing was written"; }
  local bad=0 i got
  for i in "${IDX[@]}"; do
    got=$(printf '%s\n' "$out" | awk -v i="$i" '$1==i {print $2}')
    [ "$got" = "$(sha "${LOCAL[$i]}")" ] || { echo "   BAD   ${LOCAL[$i]}: $got in the pen's RAM" >&2; bad=$((bad + 1)); }
  done
  [ "$bad" -eq 0 ] || die "$bad file(s) differ in the pen's RAM: nothing was written"
}

cmd_plan() {
  echo "Batch $name: ${#IDX[@]} file(s). Writing them needs the operator's confirmation."
  local i have
  for i in "${IDX[@]}"; do
    have=$(sh_ "[ -e ${REMOTE[$i]} ] && sha256sum ${REMOTE[$i]} | cut -c1-16 || echo absent" | head -1)
    printf '  %s\n      -> %s (mode %s), %s bytes, sha256 %s\n      on the pen now: %s\n' \
      "${LOCAL[$i]#$dir/}" "${REMOTE[$i]}" "${MODE[$i]}" "$(wc -c <"${LOCAL[$i]}" | tr -d ' ')" \
      "$(sha "${LOCAL[$i]}" | cut -c1-16)" "$have"
  done
  [ -f "$dir/post.sh" ] && { echo "  post.sh runs on the pen afterwards:"; sed 's/^/      /' "$dir/post.sh"; }
  echo "  backups: $PEN_BAK/$name on the pen, $MAC_BACKUPS/$name on the Mac"
  echo "  rollback, one command: tools/pen_batch.sh rollback $name"
}

cmd_check() {
  stage
  if [ -f "$dir/check.sh" ]; then
    local out
    out=$(sh_ "b=/tmp/pen-batch/$name
$(cat "$dir/check.sh")
echo $DONE; exit")
    printf '%s\n' "$out"
    printf '%s\n' "$out" | grep -qx "$DONE" || die "check.sh of $name stopped early: read its lines above. Nothing was written"
  else
    echo "this batch has no check.sh"
  fi
}

cmd_apply() {
  stage
  SCRATCH=$(mktemp -d -t pen_batch); trap 'rm -rf "$SCRATCH"' EXIT
  local i bn
  mkdir -p "$MAC_BACKUPS/$name"
  # The Mac's copy of what is on the pen now, pushed by the pen over Wi-Fi.
  for i in "${IDX[@]}"; do
    bn=$(backup_name "${REMOTE[$i]}")
    sh_ "[ -e ${REMOTE[$i]} ] && curl -4 -s -m 60 --data-binary @${REMOTE[$i]} http://$MAC_IP:9072/$name--$bn >/dev/null; echo done" >/dev/null
    [ -f "$PULL_DIR/$name--$bn" ] && cp "$PULL_DIR/$name--$bn" "$MAC_BACKUPS/$name/$bn"
  done
  {
    # The pen's /bin/sh is busybox ash: no ERR trap, so a failure shows as the missing end line.
    echo "set -e; b=/tmp/pen-batch/$name; bak=$PEN_BAK/$name; mkdir -p \"\$bak\""
    for i in "${IDX[@]}"; do
      bn=$(backup_name "${REMOTE[$i]}")
      cat <<EOF
[ "\$(sha256sum "\$b/$(basename "${LOCAL[$i]}")" | cut -c1-64)" = "$(sha "${LOCAL[$i]}")" ] || { echo "the RAM copy of $(basename "${LOCAL[$i]}") changed"; exit 4; }
mkdir -p $(dirname "${REMOTE[$i]}")
[ -e ${REMOTE[$i]} ] && [ ! -e "\$bak/$bn" ] && cp -a ${REMOTE[$i]} "\$bak/$bn"
cp "\$b/$(basename "${LOCAL[$i]}")" ${REMOTE[$i]}.pen-batch && chmod ${MODE[$i]} ${REMOTE[$i]}.pen-batch && mv ${REMOTE[$i]}.pen-batch ${REMOTE[$i]}
echo "$i \$(sha256sum ${REMOTE[$i]} | cut -c1-64)"
EOF
    done
    [ -f "$dir/post.sh" ] && cat "$dir/post.sh"
    echo "sync; echo $DONE; exit"
  } >"$SCRATCH/install.sh"
  local out; out=$(sh_ "$(cat "$SCRATCH/install.sh")")
  printf '%s\n' "$out"
  local bad=0 got
  for i in "${IDX[@]}"; do
    got=$(printf '%s\n' "$out" | awk -v i="$i" '$1==i {print $2}' | tail -1)
    [ "$got" = "$(sha "${LOCAL[$i]}")" ] || { echo "   BAD   ${REMOTE[$i]}: $got" >&2; bad=$((bad + 1)); }
  done
  printf '%s\n' "$out" | grep -qx "$DONE" || { echo "the pen did not finish the batch: run 'pen_batch.sh rollback $name' now" >&2; exit 5; }
  [ "$bad" -eq 0 ] || { echo "$bad file(s) differ after the write: run 'pen_batch.sh rollback $name' now" >&2; exit 6; }
  log "applied $name: ${#IDX[@]} file(s) verified on the pen"
}

cmd_rollback() {
  SCRATCH=$(mktemp -d -t pen_batch); trap 'rm -rf "$SCRATCH"' EXIT
  local i bn
  {
    for i in "${IDX[@]}"; do
      bn=$(backup_name "${REMOTE[$i]}")
      cat <<EOF
if [ -e $PEN_BAK/$name/$bn ]; then cp -a $PEN_BAK/$name/$bn ${REMOTE[$i]}.pen-batch && mv ${REMOTE[$i]}.pen-batch ${REMOTE[$i]} && echo "restored ${REMOTE[$i]}"; else rm -f ${REMOTE[$i]} && echo "removed ${REMOTE[$i]}"; fi
EOF
    done
    [ -f "$dir/after-rollback.sh" ] && cat "$dir/after-rollback.sh"
    echo "sync; echo $DONE; exit"
  } >"$SCRATCH/rollback.sh"
  sh_ "$(cat "$SCRATCH/rollback.sh")"
}

case "$cmd" in
  plan) cmd_plan ;;
  check) cmd_check ;;
  apply) cmd_apply ;;
  rollback) cmd_rollback ;;
  *) die "unknown command $cmd" ;;
esac
