#!/bin/bash
# push_cloud_env.sh — install /userdata/vibewand/cloud.env (mode 600) on the pen
# from the local mode-600 secret files outside git. Never echoes any secret.
#
#   GLM_API_KEY, GLM_BASE_URL, GLM_MODEL, GLM_VISION_MODEL   glm-direct.env
#   TENCENTCLOUD_WSA_APIKEY                                  wsa-search.env
#   ARK_PLAN_API_KEY                                         ark-plan.env
set -euo pipefail
ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
AUDIT_DIR="${AUDIT_DIR:-/Users/zhaoliang/guazi/work/sogou-wand/.audit/203}"
GLM_ENV="$AUDIT_DIR/glm-direct.env"
WSA_ENV="$AUDIT_DIR/wsa-search.env"
ARK_ENV="$AUDIT_DIR/ark-plan.env"

[ -r "$GLM_ENV" ] || { echo "missing $GLM_ENV" >&2; exit 1; }
glm_key=$(sed -n 's/^PEN_HUB_FALLBACK_API_KEY=//p' "$GLM_ENV" | head -1)
glm_url=$(sed -n 's/^PEN_HUB_FALLBACK_BASE_URL=//p' "$GLM_ENV" | head -1)
wsa_key=""
[ -r "$WSA_ENV" ] && wsa_key=$(sed -n 's/^TENCENTCLOUD_WSA_APIKEY=//p' "$WSA_ENV" | head -1 || true)
ark_key=""
[ -r "$ARK_ENV" ] && ark_key=$(sed -n 's/^ARK_PLAN_API_KEY=//p' "$ARK_ENV" | head -1 || true)
[ -n "$glm_key" ] || { echo "no PEN_HUB_FALLBACK_API_KEY in $GLM_ENV" >&2; exit 1; }

umask 077
tmp="$(mktemp -t pen-cloud-env)"
trap 'rm -f "$tmp"' EXIT
cat >"$tmp" <<EOF
GLM_API_KEY=$glm_key
GLM_BASE_URL=${glm_url:-https://open.bigmodel.cn/api/anthropic}
GLM_MODEL=glm-4.5-air
GLM_VISION_MODEL=glm-4.6v
EOF
[ -n "$wsa_key" ] && printf 'TENCENTCLOUD_WSA_APIKEY=%s\n' "$wsa_key" >>"$tmp"
[ -n "$ark_key" ] && printf 'ARK_PLAN_API_KEY=%s\n' "$ark_key" >>"$tmp"
chmod 600 "$tmp"

"$ADB" -s "$SERIAL" push "$tmp" /userdata/vibewand/cloud.env.tmp >/dev/null
"$ADB" -s "$SERIAL" shell 'chmod 600 /userdata/vibewand/cloud.env.tmp && mv /userdata/vibewand/cloud.env.tmp /userdata/vibewand/cloud.env && sync && ls -l /userdata/vibewand/cloud.env | awk "{print \$1, \$5, \$9}"' </dev/null | tr -d '\r'
