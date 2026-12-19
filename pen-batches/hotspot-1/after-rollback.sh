# A hotspot that is on is turned off first, by the helper as it was staged: it
# runs out of RAM and would outlive its file on flash.
[ ! -f /tmp/pen-batch/hotspot-1/hotspot_once.sh ] || sh /tmp/pen-batch/hotspot-1/hotspot_once.sh ap-off
# Clear any stale QML cache beside unified files and sync flash.
rm -f /userdata/vibewand/unified/*.qmlc
sync
