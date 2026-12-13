#!/bin/bash
# fetch_203_certs.sh DIR — bring the gateway's root CA from the home server to the Mac.
#
# The pen must trust exactly the CA the gateway serves with (sogou-revival.md,
# section 2), and the set is made on the server by the deploy. This asks the
# server for the root CA and the names of its trust files through Hermes and
# writes them to DIR, which then fills pen-batches/revival-1.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:?an output directory}"
mkdir -p "$OUT"
answer=$("$HERE/../.venv/bin/python" "$HERE/hermes_run.py" script "$HERE/../deploy/203/probes/i_root_ca.sh" \
  --save "${SAVE:-/Users/zhaoliang/guazi/work/sogou-wand/.audit/hermes}/root_ca" --timeout 400)
printf '%s\n' "$answer" | grep -q -- '--- VERIFIED' || { printf '%s\n' "$answer"; exit 1; }
printf '%s\n' "$answer" | sed -n '/---PEN-HUB-PEM---/,/---PEN-HUB-JSON---/p' | sed '1d;$d' | tr -d ' \n' | base64 -d >"$OUT/revival_root_ca.pem"
printf '%s\n' "$answer" | sed -n '/---PEN-HUB-JSON---/,/---PEN-HUB-END---/p' | sed '1d;$d' >"$OUT/ca_hashes.json"
openssl x509 -in "$OUT/revival_root_ca.pem" -noout -subject -enddate -fingerprint -sha256 | sed 's/^/   /'
echo "saved to $OUT: $(ls "$OUT" | tr '\n' ' ')"
