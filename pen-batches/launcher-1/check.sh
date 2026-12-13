# Runs on the pen with $b holding the staged files in RAM. The display is not touched:
# qmlscene runs on the off-screen platform with the software renderer and is
# stopped after five seconds. A good file is still running then (exit 124) and
# its log holds no error line. The off-screen platform has no OpenGL, so the
# software renderer is required.
export QT_QPA_PLATFORM=offscreen
export QT_QUICK_BACKEND=software
export XDG_RUNTIME_DIR=/tmp/.xdg
export LD_LIBRARY_PATH=/data/system/lib:/oem/lib
cd "$b" && timeout 5 /usr/bin/qmlscene "$b/Main.qml" >"$b/qmlscene.log" 2>&1
echo "qmlscene exited with $? (124: still running when stopped, which is what a good file does)"
echo "--- qmlscene.log, $(wc -c <"$b/qmlscene.log") bytes ---"
head -30 "$b/qmlscene.log"
echo "--- error lines: $(grep -ciE 'error|is not a type|cannot|unable|failed|invalid' "$b/qmlscene.log") ---"
