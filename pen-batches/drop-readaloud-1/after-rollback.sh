# The five files post.sh took off the pen come back from this batch's backups,
# and any stale QML cache beside the unified files goes.
for f in /userdata/vibewand/unified/ReadaloudPage.qml /userdata/vibewand/unified/readaloud_once.sh /userdata/vibewand/assets/home/sig-read.png /userdata/vibewand/assets/home/glow-read.png /userdata/vibewand/assets/home/label-read.png; do
  n=$(echo "$f" | sed 's|^/||; s|/|__|g')
  [ -e "/userdata/vibewand/pen-hub-bak/drop-readaloud-1/$n" ] && cp -a "/userdata/vibewand/pen-hub-bak/drop-readaloud-1/$n" "$f"
done
rm -f /userdata/vibewand/unified/*.qmlc
sync
