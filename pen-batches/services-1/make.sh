#!/bin/bash
# Fills this batch from the tree: the wrapper and its two scripts from pen-scripts/,
# the camera helper once it exists, and config.json with the hub's address and the
# API token from the env file. The token is copied, never printed.
#
#   pen-batches/services-1/make.sh <hub ipv4> [env file]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
HUB="${1:?the IPv4 address of the hub}"
ENV_FILE="${2:-/Users/zhaoliang/guazi/work/sogou-wand/.audit/203/env}"
token=$(sed -n 's/^PEN_HUB_API_TOKEN=//p' "$ENV_FILE" | head -1)
[ -n "$token" ] || { echo "no PEN_HUB_API_TOKEN in $ENV_FILE" >&2; exit 1; }
for f in dicpen housekeeping.sh sync_lookups.sh capture_helper.sh; do
  [ -f "$ROOT/pen-scripts/$f" ] || { echo "pen-scripts/$f is not in the tree yet" >&2; exit 1; }
  cp "$ROOT/pen-scripts/$f" "$HERE/$f"
done
printf '{\n  "host_ips": ["%s"],\n  "port": 8766,\n  "api_url": "http://%s:8790",\n  "api_token": "%s"\n}\n' "$HUB" "$HUB" "$token" >"$HERE/config.json"
chmod 644 "$HERE/config.json"
echo "batch filled: $(ls "$HERE" | grep -vE 'make.sh|manifest|post.sh|check.sh' | tr '\n' ' ')"
