# Runs on the pen with $b holding the staged files in RAM. The display is not touched:
# qmlscene runs on the off-screen platform with the software renderer and is
# stopped after five seconds. qmlscene keeps running (exit 124) even when a part
# of the page is missing, as a control on the upstream screen showed, so the
# verdict is in the log: a good page writes no error line.
export QT_QPA_PLATFORM=offscreen
export QT_QUICK_BACKEND=software
export XDG_RUNTIME_DIR=/tmp/.xdg
export LD_LIBRARY_PATH=/data/system/lib:/oem/lib
cd "$b" && timeout 5 /usr/bin/qmlscene "$b/Main.qml" >"$b/qmlscene.log" 2>&1
echo "qmlscene exited with $? (124: still running when stopped)"
echo "--- qmlscene.log, $(wc -c <"$b/qmlscene.log") bytes ---"
head -30 "$b/qmlscene.log"
echo "--- error lines: $(grep -ciE 'error|is not a type|is not a |cannot|unable|failed|invalid|no such file|not available|not installed|not found' "$b/qmlscene.log") ---"
