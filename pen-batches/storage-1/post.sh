# After the files are in place: the recordings and the library move to
# /mnt/sdcard/vibewand by to_store.sh (its head says how; check.sh rehearsed it
# on this pen in its RAM). Nothing is restarted: the hook runs pen_cmd.sh afresh
# for every request, and the share server is started anew by every 传到手机. A
# recording that runs, a song that plays or the share server defers the move —
# the helpers are in place and already name the new folders — and the batch is
# applied again, or to_store.sh is run by hand, once it has ended.
U=/userdata/vibewand/unified
busy=""
sh "$U/recorder_once.sh" rec-state | grep -q '"rec":false' || busy="a recording runs"
if [ -z "$busy" ]; then
    sh "$U/recorder_once.sh" rec-state | grep -q '"share":{"on":false' || busy="the share server runs"
fi
if [ -z "$busy" ]; then
    case "$(sh "$U/lib_once.sh" lib-state)" in
        *'"phase":"playing"'* | *'"phase":"paused"'*) busy="a song plays" ;;
    esac
fi
if [ -n "$busy" ]; then
    echo "STORE-MOVE-DEFERRED: $busy, and the move waits for it. Once it has ended: sh $U/to_store.sh /userdata/vibewand /mnt/sdcard/vibewand"
else
    sh "$U/to_store.sh" /userdata/vibewand /mnt/sdcard/vibewand || { echo "STORE-MOVE-FAILED: nothing was removed; read the lines above"; exit 7; }
fi
sync
