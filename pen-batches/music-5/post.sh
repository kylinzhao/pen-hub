# After the files are in place: nothing else. No restart: the hook runs
# pen_cmd.sh afresh for every request and the share server is started anew by
# every 传到手机 and 传歌, so the next use finds the new files. A share server
# that is running keeps the old binary until it is stopped and started again.
sync
