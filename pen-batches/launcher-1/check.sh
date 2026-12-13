# Runs on the pen with $b holding the staged files in RAM. The display is not touched:
# qmlscene runs on the off-screen platform and is stopped after five seconds.
export QT_QPA_PLATFORM=offscreen
export XDG_RUNTIME_DIR=/tmp/.xdg
export LD_LIBRARY_PATH=/data/system/lib:/oem/lib
cd "$b" && timeout 5 /usr/bin/qmlscene "$b/Main.qml" >"$b/qmlscene.log" 2>&1
echo "qmlscene exited with $? (124: it was still running when stopped, which is what a good file does)"
echo "--- qmlscene.log, $(wc -c <"$b/qmlscene.log") bytes ---"
head -30 "$b/qmlscene.log"
