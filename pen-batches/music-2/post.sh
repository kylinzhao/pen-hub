# After the files are in place: the library's folder, and nothing else. No
# restart: the hook runs pen_cmd.sh afresh for every request and the share
# server is started anew by every 传到手机, so the next use finds the new files.
mkdir -p /userdata/vibewand/music/incoming
chmod 755 /userdata/vibewand/music /userdata/vibewand/music/incoming
# what earlier rounds may have left in the hook's working directory
rm -f /tmp/vibewand-pen-cmd/lib-*.in /tmp/vibewand-pen-cmd/player-state.json /tmp/vibewand-pen-cmd/player.pid
sync
echo "the library's folder is there: $(ls -d /userdata/vibewand/music/incoming)"
