#!/bin/sh
# hotspot_once.sh <ap-on|ap-off|ap-state> — the pen as a hotspot of its own, so
# that a phone can take its recordings where no Wi-Fi is shared with the pen.
# The answer is one line of JSON.
#
#   ap-on     the pen leaves the Wi-Fi it is on, becomes a hotspot with a name
#             and a password, hands out addresses, and the recorder's share
#             server (recorder_once.sh) serves on the hotspot's address.
#   ap-off    the share server and the hotspot stop, and what had the pen on
#             Wi-Fi starts again.
#   ap-state  whether the hotspot runs, its name, its password, the address a
#             phone opens, how many devices hold an address, and whether the
#             pen is on a Wi-Fi.
#
# Everything this helper makes is in WORK, which is RAM: a pen that restarts is
# as it was, and so is a start that fails on its way. The programs that had
# the pen on Wi-Fi are written down at ap-on as they ran (from /proc) and run
# that way again at ap-off, so the helper does not depend on which script
# starts Wi-Fi on the pen. The name and the password are made once and kept in
# KEYFILE: a phone that joined before joins again on its own.
#
# The hotspot ends by itself: every AP_WATCH seconds a look at the share
# server, and when two looks in a row find none, ap-off follows. The server
# has left by its idle rule then; one look that comes back short is not enough.
set -u

UNIFIED="${UNIFIED:-$(cd "$(dirname "$0")" && pwd)}"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
RECORDER="${RECORDER:-$UNIFIED/recorder_once.sh}"
HOSTAPD="${HOSTAPD:-/usr/sbin/hostapd}"
DNSMASQ="${DNSMASQ:-/usr/sbin/dnsmasq}"
IPCMD="${IPCMD:-ip}"
PIDOF="${PIDOF:-pidof}"
IFACE="${IFACE:-wlan0}"
AP_IP="${AP_IP:-10.201.126.1}"        # the pen's address on its hotspot, as the
AP_PREFIX="${AP_PREFIX:-24}"          # pen's own dnsmasq.conf has it
DHCP_RANGE="${DHCP_RANGE:-10.201.126.50,10.201.126.150}"
AP_CHANNEL="${AP_CHANNEL:-1}"         # as the pen's own hostapd.conf has it
SSID_PREFIX="${SSID_PREFIX:-TR205}"
KEYFILE="${KEYFILE:-/userdata/vibewand/hotspot.key}"   # the name and the password
URANDOM="${URANDOM:-/dev/urandom}"
STA_PROGS="${STA_PROGS:-wpa_supplicant dhcpcd udhcpc}" # what has the pen on a Wi-Fi
SHARE_NAME="${SHARE_NAME:-sharehttpd}"
PROC="${PROC:-/proc}"                 # where a pid says which program it is
AP_WAIT="${AP_WAIT:-8}"               # seconds for hostapd to say the hotspot is on
DNS_WAIT="${DNS_WAIT:-3}"             # seconds for dnsmasq to be there
STA_WAIT="${STA_WAIT:-15}"            # seconds for the pen to have an address again
AP_WATCH="${AP_WATCH:-5}"             # seconds between two looks at the share server
export UNIFIED WORK RECORDER HOSTAPD DNSMASQ IPCMD PIDOF IFACE AP_IP AP_PREFIX \
    DHCP_RANGE AP_CHANNEL SSID_PREFIX KEYFILE URANDOM STA_PROGS SHARE_NAME PROC \
    AP_WAIT DNS_WAIT STA_WAIT AP_WATCH

AP_PID="$WORK/ap-hostapd.pid"
AP_LOG="$WORK/ap-hostapd.log"
AP_CONF="$WORK/ap-hostapd.conf"
AP_SSID_FILE="$WORK/ap.ssid"
AP_PASS_FILE="$WORK/ap.pass"
DNS_PID="$WORK/ap-dnsmasq.pid"
DNS_CONF="$WORK/ap-dnsmasq.conf"
DNS_LEASES="$WORK/ap.leases"
STA_FILE="$WORK/ap-station.cmds"
OFF_LOCK="$WORK/ap-off.lock"

HOSTAPD_NAME="${HOSTAPD##*/}"
DNS_NAME="${DNSMASQ##*/}"

answer() { printf '%s\n' "$1"; exit 0; }
alive() { kill -0 "$1" 2>/dev/null; }
is_ours() {   # is_ours <pid> <program>: a live pid whose first word names our program.
              # A pid is used again once its process is gone, and a stale file
              # must never make this helper stop somebody else's process.
    [ -n "$1" ] && alive "$1" && [ -r "$PROC/$1/cmdline" ] \
        && tr '\0' '\n' 2>/dev/null <"$PROC/$1/cmdline" | head -n 1 | grep -q "$2"
}
cmd_of() { tr '\0' ' ' 2>/dev/null <"$PROC/$1/cmdline"; printf ' '; }
daemons() {   # daemons <pid file> <program> [<words of its command line>]: the live
              # pids of a program this helper started, by its pid file and by its
              # name. The pen's pidof names every process it finds on one line,
              # a space between (a share server and the request it is serving),
              # so every word is a pid. With the words, a pid counts only when
              # its command line carries them, so a dnsmasq of somebody else's
              # is left alone.
    for p in $(cat "$1" 2>/dev/null; "$PIDOF" "$2" 2>/dev/null); do
        is_ours "$p" "$2" || continue
        [ -z "${3:-}" ] || cmd_of "$p" | grep -q -- "$3" || continue
        printf '%s\n' "$p"
    done
}
stop_daemons() {   # stop_daemons <pid file> <program> <words> <signal>
    for p in $(daemons "$1" "$2" "$3"); do kill "-$4" "$p" 2>/dev/null; done
}
now() { date +%s; }
wlan_ip() {   # the interface's IPv4 address, the field after "inet"; nothing off Wi-Fi
    "$IPCMD" -4 -o addr show "$IFACE" 2>/dev/null \
        | awk '{ for (i = 1; i < NF; i++) if ($i == "inet") { split($(i + 1), a, "/"); print a[1]; exit } }'
}
wifi_json() {   # whether the pen is on a Wi-Fi, by the address it has; a hotspot is not one
    if hotspot || [ -z "$(wlan_ip)" ]; then printf '{"on":false}'; else printf '{"on":true}'; fi
}
hotspot() { [ -n "$(daemons "$AP_PID" "$HOSTAPD_NAME" "$AP_CONF")" ]; }

key() {   # the name and the password of the hotspot: those of KEYFILE, or made
          # once and kept there. The name ends in the last two bytes of the
          # pen's address, so two pens are two names.
    if [ -r "$KEYFILE" ]; then
        ssid=$(sed -n '1p' "$KEYFILE" 2>/dev/null)
        pass=$(sed -n '2p' "$KEYFILE" 2>/dev/null)
        [ -n "$ssid" ] && [ -n "$pass" ] && return 0
    fi
    tail_=$("$IPCMD" link show "$IFACE" 2>/dev/null \
            | sed -n 's/.*link\/ether [0-9a-fA-F:]*:\([0-9a-fA-F]\{2\}\):\([0-9a-fA-F]\{2\}\).*/\1\2/p')
    case "$tail_" in ''|*[!0-9a-fA-F]*) tail_=$(printf '%04d' $(( $(head -c 4 "$URANDOM" | cksum | cut -d' ' -f1) % 10000 ))) ;; esac
    ssid="$SSID_PREFIX-$tail_"
    pass=$(printf '%08d' $(( $(head -c 4 "$URANDOM" | cksum | cut -d' ' -f1) % 100000000 )))
    mkdir -p "$(dirname "$KEYFILE")" 2>/dev/null
    { printf '%s\n%s\n' "$ssid" "$pass" >"$KEYFILE.$$" && mv -f "$KEYFILE.$$" "$KEYFILE"; } 2>/dev/null \
        || { rm -f "$KEYFILE.$$" 2>/dev/null; return 1; }
    chmod 600 "$KEYFILE" 2>/dev/null
}

stop_station() {   # what has the pen on Wi-Fi is written down as it ran, then stopped
    : >"$STA_FILE"
    for prog in $STA_PROGS; do
        for p in $("$PIDOF" "$prog" 2>/dev/null); do
            is_ours "$p" "$prog" || continue
            line=$(cmd_of "$p")
            case "$line" in *" $IFACE "*) ;; *) continue ;; esac   # only the one of our interface
            grep -q -F -x -- "$line" "$STA_FILE" 2>/dev/null || printf '%s\n' "$line" >>"$STA_FILE"
        done
    done
    # wpa_supplicant leaves by its own door when it can: it shuts what it holds
    # with the driver (a scan above all) before it goes.
    command -v wpa_cli >/dev/null 2>&1 && wpa_cli -i "$IFACE" terminate >/dev/null 2>&1
    for prog in $STA_PROGS; do
        for p in $("$PIDOF" "$prog" 2>/dev/null); do
            is_ours "$p" "$prog" && cmd_of "$p" | grep -q -- " $IFACE " && kill "$p" 2>/dev/null
        done
    done
    gone=$(now)
    while [ "$(( $(now) - gone ))" -lt 3 ]; do
        left=""
        for prog in $STA_PROGS; do
            for p in $("$PIDOF" "$prog" 2>/dev/null); do
                is_ours "$p" "$prog" && cmd_of "$p" | grep -q -- " $IFACE " && left="$left $p"
            done
        done
        [ -n "$left" ] || break
        sleep 0.1
    done
    for p in $left; do kill -9 "$p" 2>/dev/null; done
    "$IPCMD" addr flush dev "$IFACE" >/dev/null 2>&1
    "$IPCMD" route flush dev "$IFACE" >/dev/null 2>&1 || "$IPCMD" route flush >/dev/null 2>&1
    return 0
}

start_station() {   # what had the pen on Wi-Fi, run the way it ran: 0 once there is an address
    [ -s "$STA_FILE" ] || return 1
    "$IPCMD" link set "$IFACE" up >/dev/null 2>&1
    while read -r line; do
        [ -n "$line" ] || continue
        ( ( trap '' HUP; exec sh -c "$line" ) >/dev/null 2>&1 </dev/null & )
    done <"$STA_FILE"
    waited=$(now)
    while [ "$(( $(now) - waited ))" -lt "$STA_WAIT" ]; do
        [ -n "$(wlan_ip)" ] && return 0
        sleep 0.5
    done
    [ -n "$(wlan_ip)" ]
}

ap_up() {   # hostapd with its configuration in RAM: 0 once its log says the hotspot is on
    key || return 3
    printf '%s' "$ssid" >"$AP_SSID_FILE"
    printf '%s' "$pass" >"$AP_PASS_FILE"
    # This hostapd (2.6, built without -f) writes to stdout only: it is kept in
    # the foreground and its output is the log the answer reads back.
    #
    # WMM and management frame protection stay off, and the beacon hostapd hands
    # the driver first is the one it keeps (2026-12-16, on the real pen): with
    # WMM on, hostapd hands a second, different beacon once its WPA state machine
    # is up, the driver of this pen keeps the first, and message 3 of the
    # handshake carries the second. A client that finds the two different drops
    # the handshake (a Mac says reason 17, a phone just waits), so no device
    # could join. With both off, the two beacons are the same and a Mac joined.
    ( umask 077
      printf 'interface=%s\ndriver=nl80211\nssid=%s\nhw_mode=g\nchannel=%s\nauth_algs=1\nwpa=2\nwpa_key_mgmt=WPA-PSK\nwpa_passphrase=%s\nwpa_pairwise=CCMP\nrsn_pairwise=CCMP\nieee80211w=0\nwmm_enabled=0\nlogger_stdout=-1\nlogger_stdout_level=2\n' \
          "$IFACE" "$ssid" "$AP_CHANNEL" "$pass" >"$AP_CONF" ) || return 3
    rm -f "$AP_PID" "$AP_LOG"
    # Started away from this shell and off its stdio, so that a stop of it later
    # is not the end of a job this shell reports.
    ( ( trap '' HUP
        exec "$HOSTAPD" -P "$AP_PID" "$AP_CONF" ) >>"$AP_LOG" 2>&1 </dev/null & )
    waited=$(now)
    while [ "$(( $(now) - waited ))" -lt "$AP_WAIT" ]; do
        grep -q 'AP-ENABLED' "$AP_LOG" 2>/dev/null && return 0
        if [ -s "$AP_PID" ] && ! alive "$(cat "$AP_PID" 2>/dev/null)"; then
            return 1
        fi
        sleep 0.2
    done
    grep -q 'AP-ENABLED' "$AP_LOG" 2>/dev/null
}

dns_up() {   # the pen's address on its hotspot, and dnsmasq to hand out the others
    "$IPCMD" addr add "$AP_IP/$AP_PREFIX" dev "$IFACE" >/dev/null 2>&1 || return 1
    ( umask 077
      printf 'user=root\ninterface=%s\nbind-interfaces\nlisten-address=%s\ndhcp-range=%s,12h\ndhcp-option=3,%s\ndhcp-leasefile=%s\ndhcp-authoritative\nno-resolv\n' \
          "$IFACE" "$AP_IP" "$DHCP_RANGE" "$AP_IP" "$DNS_LEASES" >"$DNS_CONF" ) || return 1
    rm -f "$DNS_PID"
    ( ( trap '' HUP
        exec "$DNSMASQ" --conf-file="$DNS_CONF" --pid-file="$DNS_PID" ) >/dev/null 2>&1 </dev/null & )
    waited=$(now)
    while [ "$(( $(now) - waited ))" -lt "$DNS_WAIT" ] && ! [ -n "$(daemons "$DNS_PID" "$DNS_NAME" "$DNS_CONF")" ]; do
        sleep 0.1
    done
    [ -n "$(daemons "$DNS_PID" "$DNS_NAME" "$DNS_CONF")" ]
}

hotspot_off() {   # the hotspot and what hands out addresses on it; the pen is not
                  # put back on a Wi-Fi here
    stop_daemons "$DNS_PID" "$DNS_NAME" "$DNS_CONF" TERM
    stop_daemons "$AP_PID" "$HOSTAPD_NAME" "$AP_CONF" TERM
    sleep 0.3
    stop_daemons "$DNS_PID" "$DNS_NAME" "$DNS_CONF" KILL
    stop_daemons "$AP_PID" "$HOSTAPD_NAME" "$AP_CONF" KILL
    "$IPCMD" link set "$IFACE" down >/dev/null 2>&1
    "$IPCMD" addr flush dev "$IFACE" >/dev/null 2>&1
    rm -f "$AP_PID" "$DNS_PID" "$AP_CONF" "$DNS_CONF" "$AP_LOG" "$DNS_LEASES" \
        "$AP_SSID_FILE" "$AP_PASS_FILE"
    return 0
}

last_log() {   # the last line hostapd wrote, as one word of JSON can hold it
    sed -n '$p' "$AP_LOG" 2>/dev/null | tr -d '\\"' | cut -c1-120
}

url_of_share() {   # the address a phone opens, from the recorder's own answer
    "$RECORDER" rec-state 2>/dev/null | sed -n 's/.*"url":"\([^"]*\)".*/\1/p'
}

ap_json() {   # the ap object of every answer
    if hotspot; then
        stations=0
        [ ! -f "$DNS_LEASES" ] || stations=$(wc -l <"$DNS_LEASES" | tr -d ' ')
        printf '{"on":true,"ssid":"%s","pass":"%s","url":"%s","stations":%s}' \
            "$(cat "$AP_SSID_FILE" 2>/dev/null)" "$(cat "$AP_PASS_FILE" 2>/dev/null)" \
            "$(url_of_share)" "${stations:-0}"
    else
        printf '{"on":false}'
    fi
}

watch_share() {   # the hotspot goes when two looks in a row find no share
                  # server (it has left by its idle rule) or no hostapd (something
                  # else took the interface down: the stock app's own Wi-Fi
                  # reconnect did on 2026-12-16, 21:19): the server would serve
                  # nobody. Two looks, because one is no proof (that evening a
                  # look that misread pidof's answer took the hotspot away from
                  # a phone on its first page).
    ( trap '' HUP
      missed=0
      while :; do
          seen=$(daemons "$WORK/share.pid" "$SHARE_NAME")
          ap=$(hotspot && echo on)
          [ -z "${AP_WATCH_LOG:-}" ] || printf '%s seen=%s ap=%s pidfile=%s\n' "$(date +%T)" \
              "${seen:-none}" "${ap:-off}" "$(cat "$WORK/share.pid" 2>/dev/null)" >>"$AP_WATCH_LOG"
          if [ -n "$seen" ] && [ -n "$ap" ]; then
              missed=0
          else
              missed=$((missed + 1))
              [ "$missed" -lt 2 ] || break
          fi
          sleep "$AP_WATCH"
      done
      exec sh "$0" ap-off ) >/dev/null 2>&1 </dev/null &
    return 0
}

kind="${1:-}"
mkdir -p "$WORK" 2>/dev/null
[ -d "$WORK" ] || answer '{"ok":false,"error":"no_work"}'

case "$kind" in
    ap-on)
        if hotspot; then
            "$RECORDER" rec-share-on >/dev/null 2>&1
            answer "{\"ok\":true,\"ap\":$(ap_json)}"
        fi
        # What is missing is said before anything is stopped: a pen without
        # the tools stays on its Wi-Fi.
        { [ -x "$HOSTAPD" ] || command -v "$HOSTAPD" >/dev/null 2>&1; } \
            || answer '{"ok":false,"error":"no_tool","tool":"hostapd","ap":{"on":false}}'
        { [ -x "$DNSMASQ" ] || command -v "$DNSMASQ" >/dev/null 2>&1; } \
            || answer '{"ok":false,"error":"no_tool","tool":"dnsmasq","ap":{"on":false}}'
        key || answer '{"ok":false,"error":"no_key","ap":{"on":false}}'
        why=""
        stop_station
        ap_up || why=hostapd
        [ -n "$why" ] || { dns_up || why=dnsmasq; }
        [ -n "$why" ] || { "$RECORDER" rec-share-on 2>/dev/null | grep -q '"ok":true' || why=no_server; }
        if [ -n "$why" ]; then
            # A start that fails anywhere leaves the pen as it was.
            log=$(last_log)
            hotspot_off
            start_station
            rm -f "$STA_FILE"
            answer "{\"ok\":false,\"error\":\"$why\",\"log\":\"$log\",\"ap\":{\"on\":false},\"wifi\":$(wifi_json)}"
        fi
        watch_share
        answer "{\"ok\":true,\"ap\":$(ap_json)}"
        ;;
    ap-off)
        # Two may come at once, a tap and the watcher after the share server: the
        # first does the work, the second waits for it and answers the same state.
        waited=$(now)
        while ! mkdir "$OFF_LOCK" 2>/dev/null; do
            [ "$(( $(now) - waited ))" -lt "$((STA_WAIT + 10))" ] || break
            sleep 0.2
        done
        trap 'rmdir "$OFF_LOCK" 2>/dev/null' EXIT
        # The share server of the hotspot is stopped with it, also when
        # hostapd is already gone: it serves on the hotspot's address and
        # nowhere else. A share on a Wi-Fi, at another address, is not ours.
        if hotspot || [ "$(cat "$WORK/share.ip" 2>/dev/null)" = "$AP_IP" ]; then
            "$RECORDER" rec-share-off >/dev/null 2>&1
        fi
        if hotspot || [ -s "$STA_FILE" ]; then
            hotspot_off
            start_station
            rm -f "$STA_FILE"
        fi
        answer "{\"ok\":true,\"ap\":{\"on\":false},\"wifi\":$(wifi_json)}"
        ;;
    ap-state)
        answer "{\"ok\":true,\"ap\":$(ap_json),\"wifi\":$(wifi_json)}"
        ;;
    *)
        answer '{"ok":false,"error":"unknown_verb"}'
        ;;
esac
