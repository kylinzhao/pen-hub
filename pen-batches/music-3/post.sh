# After the files are in place: the QML cache of the home and of the stock
# stack's pages goes, so that the next start of the app reads the new pages
# and not a compiled copy of the old ones. The app is restarted afterwards by
# tools/pen_restart.sh, which looks at who runs it first.
rm -f /userdata/vibewand/unified/*.qmlc /userdata/vibewand/unified/*.jsc
sync
echo "the QML caches are gone: $(ls /userdata/vibewand/unified/*.qmlc 2>/dev/null | wc -l) left"
