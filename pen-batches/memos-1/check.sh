# Runs on the pen with $b holding the staged files in RAM.
set -e
for name in memo_once recorder_once voice_once; do
    sh -n "$b/$name.sh"
done

probe=$(mktemp -d "$b/memo-check.XXXXXX")
server=""
trap '[ -z "$server" ] || kill "$server" 2>/dev/null || :; rm -rf "$probe"' EXIT
export WORK="$probe/work" REC_DIR="$probe/recordings" VW_DIR="$probe/vibewand"
export MEMO_DIR="$probe/memos" UNIFIED="$b"
mkdir -p "$WORK"
sox -n -r 16000 -c 1 -b 16 "$WORK/voice.wav" synth 1 sine 440
result=$(sh "$b/memo_once.sh" keep)
printf '%s\n' "$result" | grep -q '"error":"offline"'
id=$(cut -f1 "$REC_DIR/index.tsv")
[ -s "$REC_DIR/$id.mp3" ] && [ ! -e "$WORK/voice.wav" ]

"$b/sharehttpd" 127.0.0.1 18817 482913 "$REC_DIR" "$b/share-index.html" &
server=$!
tries=0
until curl -4 -fsS --max-time 2 http://127.0.0.1:18817/482913/api/list >"$probe/list"; do
    tries=$((tries + 1))
    [ "$tries" -lt 5 ] || exit 1
    sleep 1
done
grep -q "\"id\":\"$id\"" "$probe/list"
curl -4 -fsS --max-time 3 -o "$probe/download.mp3" "http://127.0.0.1:18817/482913/api/file/$id?dl=1"
cmp "$REC_DIR/$id.mp3" "$probe/download.mp3"
printf '%s\n' 'Offline memo saved and downloaded byte-for-byte in RAM.'
