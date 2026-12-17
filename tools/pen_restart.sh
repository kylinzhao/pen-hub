#!/bin/bash
# pen_restart.sh — the stock app restarted through its wrapper, never by hand.
#
# AGENTS.md: before the stock app is restarted, look at who runs it. The wrapper
# `/userdata/system/dicpen` in state `T`, or an app that is not its child, means
# another session is testing by hand, and both are left alone. An app started by
# hand leaves the screen unable to wake, and stops on a page push; one started
# by the wrapper does neither (2026-12-15). The wrapper's loop starts the app
# again when it exits, so this only ends the app, waits for the hook's answer
# and reads the three files that say what the panel does.
set -u

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
# adb reads nothing from stdin, so this script is safe inside a `while read` loop.
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }

# The script travels as a file: adb's shell commands stop at 4 KB, and adb
# reads nothing from stdin, so a here-document never arrives.
SCRATCH=$(mktemp -d -t pen_restart); trap 'rm -rf "$SCRATCH"' EXIT
cat >"$SCRATCH/restart.sh" <<'PEN'
# The wrapper is the dicpen script that sg_launch.sh started: its pid changes at
# every boot (it was 760 on 2026-12-15, 758 after the reboot of 2026-12-16), so
# the parent is found by its name.
W=""
for p in $(ps -ef | awk '$8 == "/bin/sh" && $9 == "/userdata/system/dicpen" {print $2 "@" $3}'); do
    pp=${p#*@}
    case "$(tr "\0" " " </proc/$pp/cmdline 2>/dev/null)" in *sg_launch.sh*) W=${p%@*} ;; esac
done
[ -n "$W" ] || { echo "no wrapper under sg_launch: nothing restarted"; exit 1; }
state=$(cut -d' ' -f3 /proc/$W/stat)
[ "$state" = "S" ] || { echo "wrapper $W is in state $state: another session's test; left alone"; exit 1; }
foreign=0
for p in $(ps -ef | awk '$8 == "/oem/bin/dicpen" {print $2}'); do
    pp=$(ps -o ppid= -p "$p" | tr -d ' '); pw=$(ps -o ppid= -p "$pp" 2>/dev/null | tr -d ' ')
    [ "$pw" = "$W" ] || foreign=$((foreign + 1))
done
[ "$foreign" = 0 ] || { echo "$foreign app(s) are not the wrapper's: left alone"; exit 1; }
n0=$(( $(wc -l <"/userdata/vibewand/logs/stock_dicpen.log") + 1 ))
for p in $(ps -ef | awk '$8 == "/oem/bin/dicpen" {print $2}'); do kill "$p" 2>/dev/null; done
t0=$(awk '{print $1}' /proc/uptime); h=""
while [ $(( $(awk '{print $1}' /proc/uptime | cut -d. -f1) - $(echo $t0 | cut -d. -f1) )) -lt 50 ]; do
    h=$(curl -s -m 2 -X POST 127.0.0.1:18791/health)
    [ -n "$h" ] && break
    sleep 2
done
echo "restarted through the wrapper in $(( $(awk '{print $1}' /proc/uptime | cut -d. -f1) - $(echo $t0 | cut -d. -f1) )) s: app x$(ps -ef | awk '$8 == "/oem/bin/dicpen"' | wc -l) ($(ps -ef | awk '$8 == "/oem/bin/dicpen" {print $2, $3}')), hook $h"
echo "preload: $(tail -n +"$n0" "/userdata/vibewand/logs/stock_dicpen.log" | sed 's/\x1b\[[0-9;]*m//g' | grep -a 'pen-hub preload' | cut -c22-90 | tr '\n' ';')"
echo "qml problems: $(tail -n +"$n0" "/userdata/vibewand/logs/stock_dicpen.log" | grep -a -ciE 'qml.*(warning|error)|unable to assign|is not a type|referenceerror|typeerror|failed to load')"
echo "panel: bl_power=$(cat /sys/class/backlight/backlight/bl_power) dpms=$(cat /sys/class/drm/card0-DPI-1/dpms) enabled=$(cat /sys/class/drm/card0-DPI-1/enabled) vop=$(cat /sys/kernel/debug/dri/0/summary 2>/dev/null | grep -o 'ACTIVE\|DISABLED' | head -1)"
PEN
"$ADB" -s "$SERIAL" push "$SCRATCH/restart.sh" /tmp/pen_restart.sh </dev/null >/dev/null 2>&1 \
    || { echo "could not stage the script in the pen's RAM" >&2; exit 1; }
sh_ 'sh /tmp/pen_restart.sh; rm -f /tmp/pen_restart.sh'
