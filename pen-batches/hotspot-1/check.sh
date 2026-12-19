# Runs on the pen with $b holding the three staged files in RAM. The hotspot is
# not opened here: that takes the pen off its Wi-Fi and is the test by hand.
sh -n "$b/hotspot_once.sh" || exit 1
sh -n "$b/pen_cmd.sh" || exit 1
[ -x "$b/hotspot_once.sh" ] || { echo "hotspot_once.sh is not executable"; exit 1; }
grep -q 'ap-\*) exec "$UNIFIED/hotspot_once.sh"' "$b/pen_cmd.sh" || { echo "the dispatcher does not hand ap-* to the helper"; exit 1; }
o=$(tr -cd '{' <"$b/RecorderPage.qml" | wc -c); c=$(tr -cd '}' <"$b/RecorderPage.qml" | wc -c)
[ "$o" = "$c" ] || { echo "RecorderPage.qml: $o braces open, $c close"; exit 1; }
[ -x /usr/sbin/hostapd ] && [ -x /usr/sbin/dnsmasq ] && echo "hostapd and dnsmasq are on the pen" || { echo "no hostapd or dnsmasq on the pen"; exit 1; }
w=/tmp/pen-batch-ram; rm -rf "$w"; mkdir -p "$w"
WORK="$w/work" KEYFILE="$w/hotspot.key" sh "$b/hotspot_once.sh" ap-state | grep -q '"ap":{"on":false}' || { echo "the helper did not answer its state"; rm -rf "$w"; exit 1; }
rm -rf "$w"
echo "staged: $(cd "$b" && sha256sum hotspot_once.sh pen_cmd.sh RecorderPage.qml | cut -c1-16 | tr '\n' ' ')"
