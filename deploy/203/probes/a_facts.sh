# N4/N5 probe A: read-only facts about the home server.
echo "user=$(whoami) home=$HOME host=$(hostname) shell=$SHELL cwd=$(pwd)"
echo "$(sw_vers | tr '\n' ' ') arch=$(uname -m)"
for t in uv git ffmpeg openssl python3.11 python3 pip3 say; do printf '%s=' "$t"; command -v "$t" || echo "-"; done
uv --version 2>&1 | head -1
df -k "$HOME" | tail -1
echo "--- listeners"
lsof -nP -iTCP -sTCP:LISTEN 2>/dev/null | awk 'NR>1 {print $9}' | sort -u | tr '\n' ' '; echo
echo "--- launch agents"
ls ~/Library/LaunchAgents | tr '\n' ' '; echo
launchctl list | grep -iE 'hermes|zhaoliang|pen-hub' | cut -c1-120
echo "--- internet"
curl -m 6 -sI https://pypi.tuna.tsinghua.edu.cn/simple/ | head -1
curl -m 6 -sI https://hf-mirror.com | head -1
echo "--- reaches the dev mac on 9072 (expect the pull server's refusal)"
curl -m 4 -s -X POST http://192.168.50.170:9072/probe-from-203 -d 'hello from 203' ; echo
echo "--- frameworks"
ls /System/Library/Frameworks | grep -E '^(Vision|AVFoundation|Accelerate)' | tr '\n' ' '; echo
echo "--- home"
ls -d ~/*/ 2>/dev/null | head -25 | tr '\n' ' '
