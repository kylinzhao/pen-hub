# Runs on the pen with $b holding the staged files in RAM. The display is not touched:
# qmlscene runs on the off-screen platform with the software renderer and is
# stopped after five seconds. qmlscene keeps running (exit 124) even when a part
# of the page is missing, as a control on the upstream screen showed, so the
# verdict is in the log: a good page writes no error line.
#
# pen_batch.sh stages the files flat, as $b/<basename>. Main.qml loads its art
# beside itself, as assets/<name>.png, so the pictures are copied into $b/assets
# first. The script exits 1 before the end marker when a picture is missing or
# the log holds an error or a warning, and pen_batch.sh check fails with it.
export QT_QPA_PLATFORM=offscreen
export QT_QUICK_BACKEND=software
export XDG_RUNTIME_DIR=/tmp/.xdg
export LD_LIBRARY_PATH=/data/system/lib:/oem/lib

mkdir -p "$b/assets"
for p in "$b"/*.png; do
  [ -f "$p" ] && cp -f "$p" "$b/assets/$(basename "$p")"
done

missing=0
for name in castle-bg.png thinking-bg.png stars-1.png stars-2.png stars-3.png owl-up.png owl-dn.png wifi.png; do
  if [ ! -s "$b/assets/$name" ]; then
    echo "MISSING asset in staged RAM: $b/assets/$name"
    missing=$((missing + 1))
  fi
done
[ "$missing" -eq 0 ] || exit 1

cd "$b" && timeout 5 /usr/bin/qmlscene "$b/Main.qml" >"$b/qmlscene.log" 2>&1
echo "qmlscene exited with $? (124: still running when stopped)"
echo "--- qmlscene.log, $(wc -c <"$b/qmlscene.log") bytes ---"
head -40 "$b/qmlscene.log"
errs=$(grep -ciE 'error|warning|QML Image:|is not a type|is not a |cannot|unable|failed|invalid|no such file|not available|not installed|not found' "$b/qmlscene.log")
echo "--- error and warning lines: $errs ---"
[ "$errs" -eq 0 ] || exit 1
