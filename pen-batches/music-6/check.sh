# Runs on the pen with $b holding the staged files in RAM. Nothing reaches
# flash before all of this passes: the helper from RAM is asked lib-list
# against the real library (it reads, it writes nothing), and the free room it
# tells must be in BYTES: more than the whole partition holds in kilobytes, and
# within the partition's size in bytes. df's own two numbers are the measure.
sh -n "$b/lib_once.sh" && echo "syntax ok: lib_once.sh" || { echo "BAD SYNTAX: lib_once.sh"; exit 1; }
before=$(sha256sum /mnt/sdcard/vibewand/music/library.tsv | cut -c1-64)
export WORK=/tmp/pen-batch-ram LIB_DIR=/mnt/sdcard/vibewand/music UNIFIED=/userdata/vibewand/unified RECORDER=/userdata/vibewand/unified/recorder_once.sh
mkdir -p "$WORK"
free=$(sh "$b/lib_once.sh" lib-list | sed -n 's/.*"free":\([0-9]*\).*/\1/p')
unset WORK LIB_DIR UNIFIED RECORDER
rm -rf "$WORK"
set -- $(df -k /mnt/sdcard/vibewand/music | awk 'NR == 2 { print $2, $4 }')
kb_all=$1; kb_free=$2
echo "df: $kb_all KB of $kb_all, $kb_free KB free; the helper says free = $free"
[ -n "$free" ] || { echo "the helper told no free room"; exit 1; }
[ "$free" -eq $(( kb_free * 1024 )) ] || { echo "free is not df's room in bytes"; exit 1; }
echo "on the page that reads: 剩余 $(( free / 1048576 )) MB"
[ "$(sha256sum /mnt/sdcard/vibewand/music/library.tsv | cut -c1-64)" = "$before" ] || { echo "the library changed"; exit 1; }
echo "music-6: the pre-flight passed"
