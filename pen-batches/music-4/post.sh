# After the files are in place: the page's compiled cache goes, so that the
# next start of the app reads the page as it now is. The helper is run afresh
# by the hook on every request. tools/pen_restart.sh restarts the app after.
rm -f /userdata/vibewand/unified/LibraryPage.qmlc
sync
