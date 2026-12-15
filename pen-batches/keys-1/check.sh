# Runs on the pen with $b holding the staged files in RAM.
for f in VolumeKeys.qml VolumeKeys.js ChatPage.qml MemoPage.qml ReadaloudPage.qml RecorderPage.qml CapturePage.qml; do
  [ -s "$b/$f" ] || { echo "MISSING $f"; exit 1; }
done
[ -x "$b/capture_once.sh" ] || { echo "capture_once.sh is not executable"; exit 1; }
# every page the batch names must be complete: the pen's Qt has no parser here, so count braces
for f in ChatPage.qml MemoPage.qml ReadaloudPage.qml RecorderPage.qml CapturePage.qml VolumeKeys.qml; do
  o=$(tr -cd '{' <"$b/$f" | wc -c); c=$(tr -cd '}' <"$b/$f" | wc -c)
  [ "$o" = "$c" ] || { echo "$f: $o braces open, $c close"; exit 1; }
done
echo "staged: $(ls "$b" | tr '\n' ' ')"
echo "the files these pages need on flash: $(ls /userdata/vibewand/unified/pen_cmd.sh /userdata/vibewand/unified/speak_once.sh /userdata/vibewand/unified/stop_speech.sh /userdata/vibewand/unified/voice_once.sh 2>&1 | grep -c '/userdata')"
