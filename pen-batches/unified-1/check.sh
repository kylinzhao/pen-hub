# Runs on the pen with $b holding the staged files in RAM.
# Checks shell syntax, ELF magic of libqthook.so, and that the castle assets
# required by CastleHome.qml are already installed on the pen.
sh -n "$b/dicpen" && echo "syntax ok: dicpen"
sh -n "$b/capture_once.sh" && echo "syntax ok: capture_once.sh"
sh -n "$b/ask_once.sh" && echo "syntax ok: ask_once.sh"
hdr=$(head -c 4 "$b/libqthook.so" | od -An -tx1 | tr -d ' \n')
[ "$hdr" = "7f454c46" ] && echo "ELF header ok: libqthook.so ($(wc -c <"$b/libqthook.so" | tr -d ' ') bytes)" || { echo "BAD ELF header: $hdr"; exit 1; }
for a in castle-bg.png wifi.png; do
  [ -s "/userdata/vibewand/assets/$a" ] && echo "asset present on pen: $a" || { echo "MISSING /userdata/vibewand/assets/$a (apply launcher-2 first)"; exit 1; }
done
for q in CastleRoot.qml CastleHome.qml CapturePage.qml; do
  [ -s "$b/$q" ] && echo "qml staged: $q ($(wc -c <"$b/$q" | tr -d ' ') bytes)" || { echo "MISSING $q"; exit 1; }
done
