# After a rollback: the helpers of the batch before name /userdata/vibewand
# again. Nothing moves back: since to_store.sh ran, the old names are links to
# /mnt/sdcard/vibewand and the recordings and the songs are found just the
# same (a file of the owner's is never moved twice for a rollback); before it
# ran, the old folders are the real ones, as they were.
ls -ld /userdata/vibewand/recordings /userdata/vibewand/music 2>&1 || true
sync
