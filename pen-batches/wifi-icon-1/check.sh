# Runs on the pen with $b holding the staged files in RAM, flat: the two files
# of the batch by their names. Nothing reaches flash before this passes: the
# shell parses under the pen's ash, the home carries the probe binding, and the
# staged housekeeping really writes net.json with wifi and hub in it.
sh -n "$b/housekeeping.sh" || { echo "housekeeping.sh does not parse under this sh"; exit 1; }

grep -q 'Kit.readState("net", function(frame) {' "$b/CastleHome.qml" || { echo "the home does not read the probe"; exit 1; }
grep -q 'readonly property bool wifiConnected: netUp || (wifiManager.connectSsid !== "") || globalManager.netAvailable' "$b/CastleHome.qml" || { echo "the mark does not fall back to the factory signals"; exit 1; }
grep -q 'readonly property bool hubUp: hubSeen || globalManager.netAvailable' "$b/CastleHome.qml" || { echo "the dot has no probe source"; exit 1; }
grep -q 'color: home.hubUp ? home.pal.hub : home.pal.away' "$b/CastleHome.qml" || { echo "the dot does not use the probe"; exit 1; }
grep -q 'interval: 60000' "$b/CastleHome.qml" || { echo "the probe is not one read a minute"; exit 1; }

# The probe, for real: force the once-a-minute gate open, run the staged
# housekeeping, and wait for net.json. The wifi number here says what this pen
# sees right now; both keys must be 0 or 1, never anything else.
echo 0 >/tmp/vibewand_housekeeping
sh "$b/housekeeping.sh" >/dev/null 2>&1
n=0
until [ -s /tmp/vibewand-pen-cmd/net.json ] || [ $n -ge 12 ]; do
    sleep 0.5
    n=$((n + 1))
done
[ -s /tmp/vibewand-pen-cmd/net.json ] || { echo "housekeeping did not write net.json"; exit 1; }
net=$(cat /tmp/vibewand-pen-cmd/net.json)
case "$net" in
    *'"wifi":0'*|*'"wifi":1'*) : ;;
    *) echo "net.json has no plain wifi key: $net"; exit 1 ;;
esac
case "$net" in
    *'"hub":0'*|*'"hub":1'*) : ;;
    *) echo "net.json has no plain hub key: $net"; exit 1 ;;
esac
echo "net.json written and read: $net"
staged_castle=$(sha256sum "$b/CastleHome.qml" | cut -c1-16)
echo "staged CastleHome.qml: $staged_castle, $(wc -c <"$b/CastleHome.qml" | tr -d ' ') bytes"
