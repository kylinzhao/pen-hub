# Runs on the pen with $b holding the staged file in RAM.
sh -n "$b/ask_once.sh" || exit 1
[ -x "$b/ask_once.sh" ] || { echo "ask_once.sh is not executable"; exit 1; }
echo "staged ask_once.sh: $(sha256sum "$b/ask_once.sh" | cut -c1-16); on flash: $(sha256sum /userdata/vibewand/unified/ask_once.sh | cut -c1-16)"
