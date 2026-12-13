#!/bin/bash
# flash_tr205.sh — put the Vibe Coding Wand software on the Sogou TR205 pen.
#
# The pen's USB adb wedges on any sustained bulk transfer, so every file
# travels over Wi-Fi (a tftp get from the pen, see push_tr205.sh). adb carries
# only small commands.
#
# The work is split into steps that can each be checked on their own. The boot
# hook is installed last, because the hook is the only part that changes what
# the pen runs:
#
#   stage <dir>     push every file into <dir> on the pen and verify each one
#   verify <dir>    recompute every file's sha256 on the pen
#   host <ip> [more ips...]  addresses the pen connects to directly (port 8766)
#   hook-install    copy the wrapper from <dir> to /userdata/system/dicpen
#   hook-remove     delete /userdata/system/dicpen (the pen is factory again)
#   enter-wand      end the factory app so the launcher starts the wrapper
#   to-stock        ask the running wrapper to show the factory app
#   status          what runs on the pen now
#
# The pen also finds a hub by broadcasting on UDP 8767, but it waits only
# 450 ms for the answer and on some networks the answer comes too late. An
# address given to `host` is tried directly every few seconds, so that is the
# reliable path; use the server's address when the hub moves there.
#
# Needs tools/tr205_tftp_server.py running with base dir backups/.tftp.
set -u

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
ROOT=/Users/zhaoliang/guazi/work/sogou-wand
UPSTREAM="$ROOT/vibe-coding-wand"
PUSH="$ROOT/tools/push_tr205.sh"
HOOK=/userdata/system/dicpen
CONFIG=/userdata/vibewand/config.json

# local path (under $UPSTREAM) | name inside the destination | mode
FILES="
prebuilt/aarch64-musl/vibewandd|vibewandd|755
prebuilt/aarch64-musl/penmoused|penmoused|755
pen-ui/Main.qml|Main.qml|644
pen-ui/PetAvatar.qml|PetAvatar.qml|644
pen-scripts/bt_sp_init.sh|bt_sp_init.sh|755
pen-scripts/wifi_setup.sh|wifi_setup.sh|755
pen-scripts/vibewand_ctl.sh|vibewand_ctl.sh|755
pen-scripts/config.json|config.json|644
pen-scripts/dicpen|dicpen|755
"
for asset in "$UPSTREAM"/pen-ui/assets/*.png; do
  FILES+="pen-ui/assets/$(basename "$asset")|assets/$(basename "$asset")|644
"
done

log() { echo "[$(date '+%H:%M:%S')] $*"; }
# Every adb call reads nothing from stdin: inside a `while read` loop an
# inheriting adb hands the rest of the file list to the pen's shell.
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }
need_pen() {
  "$ADB" devices </dev/null | grep -qE "^${SERIAL}[[:space:]]+device" || { echo "the pen is not on adb" >&2; exit 2; }
}

cmd_stage() {
  local dest="$1" local_ name mode count=0
  need_pen
  sh_ "mkdir -p $dest/assets" >/dev/null
  while IFS='|' read -r local_ name mode; do
    [ -n "$local_" ] || continue
    if ! bash "$PUSH" "$UPSTREAM/$local_" "$dest/$name" "$mode" </dev/null 2>&1 | tail -1 | sed 's/^/   /'; then
      log "stage stopped: $name did not go through"; return 1
    fi
    count=$((count + 1))
  done <<< "$FILES"
  log "staged $count files into $dest"
}

cmd_verify() {
  local dest="$1" local_ name mode bad=0
  need_pen
  while IFS='|' read -r local_ name mode; do
    [ -n "$local_" ] || continue
    if [ "$name" = config.json ]; then
      printf '   --    config.json is set per pen by `host`, not compared\n'
      continue
    fi
    local want have
    want=$(shasum -a 256 "$UPSTREAM/$local_" | cut -d' ' -f1)
    have=$(sh_ "sha256sum $dest/$name 2>/dev/null" | head -1 | cut -d' ' -f1)
    if [ "$want" = "$have" ]; then printf '   ok    %s\n' "$name"; else printf '   BAD   %s\n' "$name"; bad=$((bad + 1)); fi
  done <<< "$FILES"
  log "verify: $bad file(s) differ in $dest"
  [ "$bad" -eq 0 ]
}

cmd_host() {
  need_pen
  [ $# -ge 1 ] || { echo "usage: $0 host <ip> [more ips...]" >&2; return 1; }
  local ip list="" first=1
  for ip in "$@"; do
    echo "$ip" | grep -Eq '^[0-9]{1,3}(\.[0-9]{1,3}){3}$' || { echo "not an IPv4 address: $ip" >&2; return 1; }
    [ $first -eq 1 ] || list+=", "
    list+="\"$ip\""
    first=0
  done
  sh_ "[ -d /userdata/vibewand ] || { echo 'nothing staged in /userdata/vibewand'; exit 1; }" || return 1
  sh_ "printf '%s\n' '{' '  \"host_ips\": [$list],' '  \"port\": 8766' '}' > $CONFIG.tmp && mv $CONFIG.tmp $CONFIG && sync && tr -d '\n' < $CONFIG" | tr -d '\r'
  echo
  log "the pen now connects to $* on port 8766 directly; it re-reads the file within a few seconds"
}

cmd_hook_install() {
  local src="${1:-/userdata/vibewand/dicpen}"
  need_pen
  sh_ "[ -x $src ] || { echo 'the wrapper is not at $src'; exit 1; }; cp $src $HOOK.tmp && chmod 755 $HOOK.tmp && sync && mv $HOOK.tmp $HOOK && sync && ls -la $HOOK"
  log "hook installed: the launcher runs $HOOK the next time it starts dicpen"
}

cmd_hook_remove() {
  need_pen
  sh_ "rm -f $HOOK && sync; [ -e $HOOK ] && echo 'still there' || echo 'removed $HOOK'"
  log "hook removed: the next dicpen start is the factory app"
}

cmd_enter_wand() {
  need_pen
  sh_ "[ -x $HOOK ] || { echo 'no hook installed'; exit 1; }; [ -x /userdata/vibewand/vibewandd ] || { echo 'nothing staged in /userdata/vibewand'; exit 1; }" || return 1
  sh_ 'killall -q dicpen 2>/dev/null; sleep 5; echo "vibewandd=[$(pidof vibewandd)] qmlscene=[$(pidof qmlscene)] penmoused=[$(pidof penmoused)] wrapper=[$(pgrep -f "^/bin/sh /userdata/system/dicpen" | tr "\n" " ")]"'
  log "the launcher should now be running the wrapper"
}

cmd_to_stock() {
  need_pen
  sh_ 'sh /userdata/vibewand/vibewand_ctl.sh to-stock; sleep 4; echo "vibewandd=[$(pidof vibewandd)] qmlscene=[$(pidof qmlscene)] wrapper=[$(pgrep -f "^/bin/sh /userdata/system/dicpen" | tr "\n" " ")] factory dicpen=[$(pgrep -f "^/oem/bin/dicpen" | tr "\n" " ")]"'
}

cmd_status() {
  need_pen
  sh_ '
    echo "hook        : $([ -e /userdata/system/dicpen ] && echo installed || echo not installed)"
    echo "staged      : $([ -x /userdata/vibewand/vibewandd ] && echo present in /userdata/vibewand || echo nothing in /userdata/vibewand)"
    echo "processes   : factory app=[$(pgrep -f "^/oem/bin/dicpen" | tr "\n" " ")] wrapper=[$(pgrep -f "^/bin/sh /userdata/system/dicpen" | tr "\n" " ")]"
    echo "              vibewandd=[$(pidof vibewandd)] qmlscene=[$(pidof qmlscene)] penmoused=[$(pidof penmoused)]"
    echo "launcher    : [$(pgrep -f "^ash /oem/bin/sg_launch.sh" | tr "\n" " ")] weston=[$(pidof weston)]"
    echo "host found  : [$(cat /tmp/vibewand_host.ip 2>/dev/null)]   configured: $(tr -d "\n " < '"$CONFIG"' 2>/dev/null)"
    set -- $(df -k /userdata | tail -1)
    echo "battery     : $(cat /sys/class/power_supply/battery/capacity 2>/dev/null)%   free in /userdata: $(( $4 / 1024 )) MB of $(( $2 / 1024 )) MB"
    for f in /userdata/vibewand/logs/boot_dicpen.log /userdata/vibewand/logs/vibewandd.log /userdata/vibewand/logs/qmlscene.log /userdata/vibewand/logs/penmoused.log; do
      [ -f "$f" ] && { echo "--- $(basename $f), last 6 lines ---"; tail -6 "$f" | cut -c1-150; }
    done'
}

case "${1:-}" in
  stage) cmd_stage "${2:?destination directory on the pen}" ;;
  verify) cmd_verify "${2:?destination directory on the pen}" ;;
  host) shift; cmd_host "$@" ;;
  hook-install) cmd_hook_install "${2:-}" ;;
  hook-remove) cmd_hook_remove ;;
  enter-wand) cmd_enter_wand ;;
  to-stock) cmd_to_stock ;;
  status) cmd_status ;;
  *) sed -n '2,25p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
