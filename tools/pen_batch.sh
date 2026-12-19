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
# Nothing in a real location is touched until every file has arrived in the pen's
# RAM with the right sha256. A file that exists on the pen is first copied to
# /userdata/vibewand/pen-hub-bak/<batch>/ on the pen and to $MAC_BACKUPS on the Mac.
#
# How the bytes travel is TRANSPORT, `auto` by default:
#   wifi  the pen shares a network with this Mac. It pulls each file with curl
#         from python3 -m http.server on port 9073 and pushes its backups to
#         tools/pull_server.py on 9072. adb on this pen wedges on a sustained
#         read of about 50 KB, so large files take this road.
#   usb   the pen is on the cable alone. adb push and adb pull carry one file at
#         a time, smallest first, and each must stay under MAX_USB_BYTES
#         (measured 2026-12-14: 44.7 KB pushed and 28.7 KB pulled, both verified).
#         A file over that travels in pieces of 40 KB, joined on the pen, and the
#         sha256 of the whole is checked as every file's is (2026-12-17: the 60 KB
#         dict_once.sh). A file pulled from the pen for its backup must still be
#         under it.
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

TRANSPORT="${TRANSPORT:-auto}"
MAX_USB_BYTES="${MAX_USB_BYTES:-49152}"

log() { echo "[$(date '+%H:%M:%S')] $*"; }
die() { echo "$*" >&2; exit 1; }
# adb reads nothing from stdin, so this script is safe inside a `while read` loop.
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
size() { wc -c <"$1" | tr -d ' '; }
backup_name() { echo "$1" | sed 's|^/||; s|/|__|g'; }
# Runs a command and gives up on it after the first argument's seconds: a wedged
# adbd makes its adb client wait forever.
bounded() {
  local secs=$1 pid watch rc; shift
  "$@" >/dev/null 2>&1 & pid=$!
  ( sleep "$secs"; kill "$pid" 2>/dev/null ) & watch=$!
  wait "$pid"; rc=$?
  kill "$watch" 2>/dev/null; wait "$watch" 2>/dev/null
  return $rc
}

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

case "$TRANSPORT" in
  wifi|usb) how=$TRANSPORT ;;
  auto)
    how=usb
    if [ -n "$MAC_IP" ] && lsof -nP -iTCP:9073 -sTCP:LISTEN >/dev/null 2>&1 \
      && lsof -nP -iTCP:9072 -sTCP:LISTEN >/dev/null 2>&1 \
      && [ "$(sh_ "ping -c 1 -W 1 $MAC_IP >/dev/null 2>&1 && echo up")" = up ]; then how=wifi; fi ;;
  *) die "TRANSPORT must be auto, wifi or usb" ;;
esac

# Bring the batch into the pen's RAM and check every file there.
stage() {
  local out="" i n got bad=0 order names="" piece joined=""
  if [ "$how" = wifi ]; then
    lsof -nP -iTCP:9073 -sTCP:LISTEN >/dev/null 2>&1 || die "nothing serves on 9073: python3 -m http.server 9073 --bind 0.0.0.0 --directory $SERVE"
    rm -rf "${SERVE:?}/${name:?}"; mkdir -p "$SERVE/$name"
    SCRATCH=$(mktemp -d -t pen_batch); trap 'rm -rf "$SCRATCH"' EXIT
    { echo "b=/tmp/pen-batch/$name; rm -rf \"\$b\"; mkdir -p \"\$b\" || exit 3"
      for i in "${IDX[@]}"; do
        echo "curl -4 -fsS -m 120 -o \"\$b/$(basename "${LOCAL[$i]}")\" http://$MAC_IP:9073/$name/$i || { echo \"FETCH-FAILED $i rc=\$?\"; exit 3; }"
      done
      for i in "${IDX[@]}"; do echo "echo \"$(basename "${LOCAL[$i]}") \$(sha256sum \"\$b/$(basename "${LOCAL[$i]}")\" | cut -c1-64)\""; done
      echo "echo $DONE; exit"
    } >"$SCRATCH/stage.sh"
    for i in "${IDX[@]}"; do cp "${LOCAL[$i]}" "$SERVE/$name/$i"; done
    # The script goes as a file: adb refuses a shell command over 4 KB, and a
    # line a file outgrows that past a few dozen files.
    bounded 60 "$ADB" -s "$SERIAL" push "$SCRATCH/stage.sh" "/tmp/pen-batch-$name.stage.sh" </dev/null >/dev/null \
      || die "could not hand the staging script to the pen's RAM: nothing was written"
    out=$(sh_ "sh /tmp/pen-batch-$name.stage.sh")
  else
    sh_ "b=/tmp/pen-batch/$name; rm -rf \"\$b\"; mkdir -p \"\$b\"" >/dev/null
    order=$(for i in "${IDX[@]}"; do echo "$(size "${LOCAL[$i]}") $i"; done | sort -n | cut -d' ' -f2)
    for i in $order; do
      n=$(basename "${LOCAL[$i]}")
      if [ "$(size "${LOCAL[$i]}")" -le "$MAX_USB_BYTES" ]; then
        bounded 60 "$ADB" -s "$SERIAL" push "${LOCAL[$i]}" "/tmp/pen-batch/$name/$n" \
          || die "could not push $n over USB (a wedged adbd needs the cable replugged): nothing was written"
        continue
      fi
      # Over what one push carries: in pieces of 40 KB, in the order split names
      # them (aa, ab, ...), joined on the pen and checked with the others below.
      [ -z "$SCRATCH" ] && { SCRATCH=$(mktemp -d -t pen_batch); trap 'rm -rf "$SCRATCH"' EXIT; }
      rm -rf "$SCRATCH/$n.part-"*
      split -b 40000 "${LOCAL[$i]}" "$SCRATCH/$n.part-"
      for piece in "$SCRATCH/$n.part-"*; do
        bounded 60 "$ADB" -s "$SERIAL" push "$piece" "/tmp/pen-batch/$name/$(basename "$piece")" \
          || die "could not push $n in pieces over USB (a wedged adbd needs the cable replugged): nothing was written"
      done
      joined="$joined $n"
    done
    # The pieces of one file become the file again; busybox sh lists a glob in order.
    [ -z "$joined" ] || sh_ "b=/tmp/pen-batch/$name; for f in$joined; do cat \"\$b/\$f.part-\"* >\"\$b/\$f\" && rm -f \"\$b/\$f.part-\"* || { echo JOIN-FAILED \$f; exit 3; }; done" >/dev/null
    # Every staged file's hash, as "name hash" lines. adb refuses a shell command
    # over 4 KB, so the names go in groups of under 2500 characters.
    names="" out=""
    for i in "${IDX[@]}"; do
      n=$(basename "${LOCAL[$i]}")
      if [ -n "$names" ] && [ $(( ${#names} + ${#n} )) -gt 2500 ]; then
        out+="$(sh_ "b=/tmp/pen-batch/$name; for f in $names; do echo \"\$f \$(sha256sum \"\$b/\$f\" | cut -c1-64)\"; done")"$'\n'
        names=""
      fi
      names="$names $n"
    done
    out+="$(sh_ "b=/tmp/pen-batch/$name; for f in $names; do echo \"\$f \$(sha256sum \"\$b/\$f\" | cut -c1-64)\"; done; echo $DONE")"
  fi
  printf '%s\n' "$out" | grep -qx "$DONE" || { printf '%s\n' "$out"; die "the batch did not arrive in the pen's RAM: nothing was written"; }
  for i in "${IDX[@]}"; do
    n=$(basename "${LOCAL[$i]}")
    # head -1: one file can be named twice, to two paths (services-1 installs dicpen in two places).
    got=$(printf '%s\n' "$out" | awk -v k="$n" '$1==k {print $2}' | head -1)
    [ "$got" = "$(sha "${LOCAL[$i]}")" ] || { echo "   BAD   ${LOCAL[$i]}: $got in the pen's RAM" >&2; bad=$((bad + 1)); }
  done
  [ "$bad" -eq 0 ] || die "$bad file(s) differ in the pen's RAM: nothing was written"
}

# The Mac's copy of what is on the pen now, one file per manifest line that exists there.
mac_backup() {
  local i bn have sum
  for i in "${IDX[@]}"; do
    bn=$(backup_name "${REMOTE[$i]}")
    if [ "$how" = wifi ]; then
      rm -f "$PULL_DIR/$name--$bn"
      sh_ "[ -e ${REMOTE[$i]} ] && curl -4 -s -m 60 --data-binary @${REMOTE[$i]} http://$MAC_IP:9072/$name--$bn >/dev/null; echo done" >/dev/null
      [ -e "$MAC_BACKUPS/$name/$bn" ] || [ ! -f "$PULL_DIR/$name--$bn" ] || cp "$PULL_DIR/$name--$bn" "$MAC_BACKUPS/$name/$bn"
      continue
    fi
    have=$(sh_ "[ -e ${REMOTE[$i]} ] && { wc -c <${REMOTE[$i]} | tr -d ' '; sha256sum ${REMOTE[$i]} | cut -c1-64; }")
    [ -n "$have" ] || continue
    [ "${have%%$'\n'*}" -le "$MAX_USB_BYTES" ] \
      || die "${REMOTE[$i]} is ${have%%$'\n'*} bytes on the pen, over the USB limit: the pen and this Mac need one network. Nothing was written"
    # As on the pen: the first copy of a file is kept, so a batch applied again
    # never replaces the pre-batch original with its own earlier version.
    [ -e "$MAC_BACKUPS/$name/$bn" ] && continue
    bounded 60 "$ADB" -s "$SERIAL" pull "${REMOTE[$i]}" "$MAC_BACKUPS/$name/$bn" \
      || die "could not pull ${REMOTE[$i]} over USB: nothing was written"
    sum=${have##*$'\n'}
    [ "$(sha "$MAC_BACKUPS/$name/$bn")" = "$sum" ] || die "the backup of ${REMOTE[$i]} differs from the pen: nothing was written"
  done
}

cmd_plan() {
  echo "Batch $name: ${#IDX[@]} file(s). Writing them needs the operator's confirmation."
  [ "$how" = wifi ] && echo "transport: Wi-Fi (the pen reaches this Mac at $MAC_IP)" \
    || echo "transport: USB (the pen reaches no server of this Mac; every file, or the piece it travels in, is under $MAX_USB_BYTES bytes)"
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
    # The script travels as a file: adb refuses a shell command over 4 KB, and
    # the single system's pre-flight grew past it with the plays.
    SCRATCH=${SCRATCH:-$(mktemp -d -t pen_batch)}; trap 'rm -rf "$SCRATCH"' EXIT
    { echo "b=/tmp/pen-batch/$name"
      cat "$dir/check.sh"
      echo "rm -f \"\$b/.check.sh\""
      echo "echo $DONE; exit"
    } >"$SCRATCH/check.sh"
    bounded 60 "$ADB" -s "$SERIAL" push "$SCRATCH/check.sh" "/tmp/pen-batch/$name/.check.sh" >/dev/null \
      || die "could not hand the pre-flight to the pen: nothing was written"
    out=$(sh_ "sh /tmp/pen-batch/$name/.check.sh")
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
  mac_backup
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
  # The script travels as a file: adb refuses a shell command over 4 KB ("shell
  # command too long"), and nine manifest lines already exceed that.
  bounded 60 "$ADB" -s "$SERIAL" push "$SCRATCH/install.sh" "/tmp/pen-batch/$name/.install.sh" \
    || die "could not hand the install script to the pen: nothing was written"
  local out; out=$(sh_ "sh /tmp/pen-batch/$name/.install.sh")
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
  bounded 60 "$ADB" -s "$SERIAL" push "$SCRATCH/rollback.sh" /tmp/pen-hub-rollback.sh \
    || die "could not hand the rollback script to the pen"
  sh_ "sh /tmp/pen-hub-rollback.sh; rm -f /tmp/pen-hub-rollback.sh"
}

case "$cmd" in
  plan) cmd_plan ;;
  check) cmd_check ;;
  apply) cmd_apply ;;
  rollback) cmd_rollback ;;
  *) die "unknown command $cmd" ;;
esac
