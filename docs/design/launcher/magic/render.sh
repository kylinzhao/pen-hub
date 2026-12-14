#!/bin/sh
# Re-renders every prototype in this folder with headless Chrome. Nothing else is needed.
#   <page>.html       -> <page>-1x.png (320x170, the pen's true size) and <page>-3x.png (960x510)
#   comparison.html   -> comparison.png, the three home screens at 3x, side by side
#   v2-thinking.html  -> v2-thinking-1x/3x.png (the 4.5 s frame) and v2-thinking-frames.png (1.0, 4.5 and 8.0 s)
# The thinking page animates when opened plainly. Its screenshots use #t10, #t45 and #t80, which show a still frame.
# Headless Chrome's virtual clock was tried and does not advance animations reliably, so no clock is involved here.
# Every shot has a watchdog: a screenshot can hang a run, and --virtual-time-budget=0 hangs Chrome outright.
set -eu
cd "$(dirname "$0")"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PROFILE=$(mktemp -d /tmp/magic-launcher-chrome.XXXXXX)
cleanup() { rm -rf "$PROFILE"; }
trap cleanup EXIT
shot() { # shot <scale> <W,H> <html or html#fragment> <png>
  "$CHROME" --headless=new --disable-gpu --hide-scrollbars --no-first-run --user-data-dir="$PROFILE" \
    --force-device-scale-factor="$1" --window-size="$2" --screenshot="$4" "$3" >/dev/null 2>&1 &
  pid=$!; n=0
  while kill -0 "$pid" 2>/dev/null && [ "$n" -lt 40 ]; do sleep 1; n=$((n + 1)); done
  if kill -0 "$pid" 2>/dev/null; then
    kill -TERM "$pid" 2>/dev/null; wait "$pid" 2>/dev/null || true
    echo "render.sh: $3 did not finish in 40 s" >&2; return 1
  fi
  wait "$pid" || { echo "render.sh: Chrome failed on $3" >&2; return 1; }
}
for p in v1-home v2-home v3-home; do
  shot 1 320,170 "$p.html" "$p-1x.png"
  shot 3 320,170 "$p.html" "$p-3x.png"
done
here=$(pwd)
shot 1 320,170 "file://$here/v2-thinking.html#t45" v2-thinking-1x.png
shot 3 320,170 "file://$here/v2-thinking.html#t45" v2-thinking-3x.png
# three moments of the wait, stacked into one picture
i=1
for t in t10 t45 t80; do shot 3 320,170 "file://$here/v2-thinking.html#$t" "$PROFILE/f$i.png"; i=$((i + 1)); done
cat > "$PROFILE/frames.html" <<HTML
<!doctype html><meta charset="utf-8"><style>
html,body{margin:0;width:984px;height:1656px;overflow:hidden;background:#14141c;color:#f2f2f6;
font-family:"Noto Sans SC","PingFang SC","Hiragino Sans GB",sans-serif}
figure{margin:0 0 12px 12px;padding-top:10px}figcaption{font-size:20px;line-height:24px;height:24px}img{display:block;width:960px;height:510px}
</style>
<figure><figcaption>第 1 秒：猫头鹰叼着信从左边飞来</figcaption><img src="file://$PROFILE/f1.png"></figure>
<figure><figcaption>第 4.5 秒：飞到一半。星星在闪，字后面的点在跳，翅膀在扇</figcaption><img src="file://$PROFILE/f2.png"></figure>
<figure><figcaption>第 8 秒：停在右边等回答，回答到了就换成一页答案</figcaption><img src="file://$PROFILE/f3.png"></figure>
HTML
shot 1 984,1656 "$PROFILE/frames.html" v2-thinking-frames.png
shot 1 2928,580 comparison.html comparison.png
for f in *.png; do
  printf '%s ' "$f"; sips -g pixelWidth -g pixelHeight "$f" | awk '/pixel/{printf "%s ", $2} END{print ""}'
done
