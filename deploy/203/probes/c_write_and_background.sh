# N4 probe C: a script may write a file, and a process it starts in the background.
mkdir -p ~/pen-hub/probe
date '+%Y-%m-%d %H:%M:%S' > ~/pen-hub/probe/written_by_c.txt
nohup sleep 900 >/dev/null 2>&1 &
echo "background pid=$!"
ls -la ~/pen-hub/probe/ | tail -1
