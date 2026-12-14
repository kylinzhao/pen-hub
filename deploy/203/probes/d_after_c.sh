# N4 probe D: did the file from probe C survive, and is its background process still alive?
echo "file: $(cat ~/pen-hub/probe/written_by_c.txt 2>&1)"
pgrep -fl 'sleep 900' || echo "the background process is gone"
echo "cwd of this run: $(pwd)"
