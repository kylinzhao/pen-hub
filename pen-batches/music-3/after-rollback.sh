# After a rollback: the QML caches go again, so that the app reads the pages
# that were put back, and the card's pictures (new in this batch) are gone
# with it. The app is restarted afterwards by tools/pen_restart.sh.
rm -f /userdata/vibewand/unified/*.qmlc /userdata/vibewand/unified/*.jsc
rm -f /userdata/vibewand/assets/home/sig-library.png /userdata/vibewand/assets/home/glow-library.png /userdata/vibewand/assets/home/label-library.png
sync
