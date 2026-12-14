#!/bin/bash
# deploy_203.sh [worktree] — put the committed tree of a worktree on the home server.
#
# The server has no SSH. This bundles HEAD with git archive, so only committed work
# ships, serves the bundle and the environment file over the LAN from the dev Mac,
# and runs deploy/203/apply.sh on the server through Hermes. It takes one to five
# minutes. The exit status is 0 only for VERIFIED, on the `--- ... ---` line printed
# before the output. VERIFIED means the script ran and its output came back intact.
#
#   scripts/make_203_env.sh                 # once: the env file, outside the repository
#   python3 tools/pull_server.py /tmp/pen-lane/pull 9072 &
#   python3 -m http.server 9073 --bind 0.0.0.0 --directory /tmp/pen-lane/serve &
#   scripts/deploy_203.sh
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
WT="$(cd "${1:-$HERE/..}" && pwd)"
ENV_FILE="${ENV_FILE:-/Users/zhaoliang/guazi/work/sogou-wand/.audit/203/env}"
SERVE="${SERVE:-/tmp/pen-lane/serve}"
SAVE="${SAVE:-/Users/zhaoliang/guazi/work/sogou-wand/.audit/hermes}"

[ -n "$(git -C "$WT" status --porcelain --untracked-files=no)" ] && {
  echo "uncommitted changes in $WT: commit first, only committed work ships" >&2; exit 1; }
[ -r "$ENV_FILE" ] || { echo "no env file at $ENV_FILE (scripts/make_203_env.sh)" >&2; exit 1; }
MAC_IP=$(ipconfig getifaddr en0 2>/dev/null)
[ -n "$MAC_IP" ] || { echo "cannot determine Mac IP" >&2; exit 2; }
lsof -nP -iTCP:9073 -sTCP:LISTEN >/dev/null 2>&1 || { echo "nothing serves on 9073" >&2; exit 2; }

SHA=$(git -C "$WT" rev-parse --short=12 HEAD)
mkdir -p "$SERVE/deploy"
BUNDLE="$SERVE/deploy/pen-hub-$SHA.tar.gz"
git -C "$WT" archive --format=tar.gz -o "$BUNDLE" HEAD
FULL=$(shasum -a 256 "$BUNDLE" | cut -d' ' -f1)
# The env file is served for the length of the deploy only.
install -m 600 "$ENV_FILE" "$SERVE/deploy/env-$SHA"
trap 'rm -f "$SERVE/deploy/env-$SHA"' EXIT

script="$(mktemp -t pen-hub-deploy)"
sed -e "s|__SHA__|$SHA|g" -e "s|__FULL__|$FULL|" \
    -e "s|__BUNDLE_URL__|http://$MAC_IP:9073/deploy/pen-hub-$SHA.tar.gz|" \
    -e "s|__ENV_URL__|http://$MAC_IP:9073/deploy/env-$SHA|" \
    "$WT/deploy/203/apply.sh.template" >"$script"
echo "deploying $SHA ($(wc -c <"$BUNDLE" | tr -d ' ') bytes, sha256 ${FULL:0:12}) from $WT"
"$HERE/../.venv/bin/python" "$HERE/hermes_run.py" script "$script" --save "$SAVE/deploy-$SHA-$(date +%H%M%S)" --timeout 900
