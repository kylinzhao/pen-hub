# N5 probe F: pull a 5 MB file from the dev Mac over the LAN; report its hash and the time.
mkdir -p ~/pen-hub/probe
start=$(date +%s)
if curl -m 60 -fsS -o ~/pen-hub/probe/pulled.bin http://192.168.50.170:9073/probe-n5.bin; then
  echo "pulled sha256=$(shasum -a 256 ~/pen-hub/probe/pulled.bin | cut -d' ' -f1) bytes=$(wc -c < ~/pen-hub/probe/pulled.bin | tr -d ' ') seconds=$(( $(date +%s) - start ))"
else
  echo "pull failed rc=$?"
fi
