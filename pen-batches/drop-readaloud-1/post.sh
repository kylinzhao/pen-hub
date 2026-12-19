# The five files nothing opens any more (the page, its helper and the three
# pictures of its card) go into this batch's backups and off the pen; a stale
# QML cache goes with them. after-rollback.sh puts the five back.
for f in /userdata/vibewand/unified/ReadaloudPage.qml /userdata/vibewand/unified/readaloud_once.sh /userdata/vibewand/assets/home/sig-read.png /userdata/vibewand/assets/home/glow-read.png /userdata/vibewand/assets/home/label-read.png; do
  n=$(echo "$f" | sed 's|^/||; s|/|__|g')
  if [ -e "$f" ] && [ ! -e "$bak/$n" ]; then
    cp -a "$f" "$bak/$n" || { echo "could not keep $f: run 'tools/pen_batch.sh rollback drop-readaloud-1' now"; exit 7; }
  fi
  rm -f "$f"
done
rm -f /userdata/vibewand/unified/*.qmlc
sync
