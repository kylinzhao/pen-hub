# The gateway's root CA and the names of its trust files, for the pen's batch revival-1.
# The output is small on purpose: about 2 KB base64 and one JSON line.
R=$HOME/pen-hub/shared/data/revival-certs
[ -f $R/revival_root_ca.pem ] && [ -f $R/ca_hashes.json ] || { echo "no certificate set in $R yet"; exit 3; }
echo "---PEN-HUB-PEM---"
base64 < $R/revival_root_ca.pem | tr -d '\n'
echo
echo "---PEN-HUB-JSON---"
cat $R/ca_hashes.json
echo
echo "---PEN-HUB-END---"
