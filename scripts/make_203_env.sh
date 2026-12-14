#!/bin/bash
# make_203_env.sh [OUT] — the environment file the home server's services read.
#
# OUT is outside any repository; the default is sogou-wand/.audit/203/env. The
# Hermes key comes from its own file (the line starting `API密钥:`) and is never
# printed. The API token is made once and kept on a rerun, because the pen's
# config.json carries the same token for its sync. The owner's passphrase hash
# (README, "Set the passphrase") and any PEN_HUB_FALLBACK_* lines already in OUT
# are kept on a rerun, line for line. If a sibling glm-direct.env lies beside
# OUT, each of its PEN_HUB_FALLBACK_* lines is added for a name OUT does not
# have yet. No value is ever printed; only the names written are echoed. After
# changing a value by hand, deploy again: the deploy copies this file to
# ~/pen-hub/shared/env on the server with mode 600.
set -euo pipefail

KEY_FILE="${PEN_HUB_HERMES_KEY_FILE:-$HOME/SynologyDrive/secrets/xiaosi-api-access.txt}"
OUT="${1:-/Users/zhaoliang/guazi/work/sogou-wand/.audit/203/env}"
GLM_ENV="$(dirname "$OUT")/glm-direct.env"
WSA_ENV="$(dirname "$OUT")/wsa-search.env"

key=$(sed -n 's/^API密钥[:：][[:space:]]*//p' "$KEY_FILE" | head -1 | tr -d '[:space:]')
[ -n "$key" ] || { echo "no line starting with API密钥: in $KEY_FILE" >&2; exit 1; }
token=$(sed -n 's/^PEN_HUB_API_TOKEN=//p' "$OUT" 2>/dev/null | head -1 || true)
[ -n "$token" ] || token=$(openssl rand -hex 24)
# The owner's passphrase hash is added by hand once the owner has chosen one
# (README, "Set the passphrase"), and a rerun keeps that line as it is.
owner_hash=$(sed -n '/^PEN_HUB_OWNER_PASSWORD_HASH=/p' "$OUT" 2>/dev/null | head -1 || true)

umask 077
tmp=$(mktemp -t pen-hub-env)
trap 'rm -f "$tmp"' EXIT
cat >"$tmp" <<EOF
# pen-hub on the home server. Read by deploy/203/run-service.sh. Never in a repository.
PEN_HUB_HERMES_BASE_URL=http://127.0.0.1:8642/v1
PEN_HUB_HERMES_MODEL=hermes-agent
PEN_HUB_HERMES_API_KEY=$key
PEN_HUB_API_TOKEN=$token
PEN_HUB_HTTP_PORT=8790
HF_ENDPOINT=https://hf-mirror.com
EOF
[ -n "$owner_hash" ] && printf '%s\n' "$owner_hash" >>"$tmp"

# Keep every PEN_HUB_FALLBACK_* line OUT already has, as it is, and add each
# line of glm-direct.env whose name OUT does not have. OUT is read first and the
# first line of a name is the one kept, so a value edited by hand in OUT is
# never replaced by an older one from glm-direct.env.
fallback_sources=()
[ -r "$OUT" ] && fallback_sources+=("$OUT")
[ -r "$GLM_ENV" ] && fallback_sources+=("$GLM_ENV")
if [ "${#fallback_sources[@]}" -gt 0 ]; then
  awk '
    { line = $0; sub(/\r$/, "", line); sub(/^[ \t]*export[ \t]+/, "", line) }
    line ~ /^PEN_HUB_FALLBACK_[A-Z0-9_]+=/ {
      name = substr(line, 1, index(line, "=") - 1)
      if (name in seen) next
      seen[name] = 1
      print line
    }
  ' "${fallback_sources[@]}" >>"$tmp"
fi

# Preserve PEN_HUB_WSA_API_KEY in OUT, or fill it from sibling wsa-search.env.
wsa_line=$(sed -n '/^PEN_HUB_WSA_API_KEY=/p' "$OUT" 2>/dev/null | head -1 || true)
if [ -z "$wsa_line" ] && [ -r "$WSA_ENV" ]; then
  wsa_val=$(sed -n 's/^TENCENTCLOUD_WSA_APIKEY=//p' "$WSA_ENV" 2>/dev/null | head -1 || true)
  [ -n "$wsa_val" ] && wsa_line="PEN_HUB_WSA_API_KEY=$wsa_val"
fi
[ -n "$wsa_line" ] && printf '%s\n' "$wsa_line" >>"$tmp"

mkdir -p "$(dirname "$OUT")"
mv -f "$tmp" "$OUT"
chmod 600 "$OUT"
echo "$(grep -c '=' "$OUT") settings written to $OUT (mode 600):"
grep -o '^[A-Z0-9_]*=' "$OUT" | tr -d '=' | tr '\n' ' '
echo
