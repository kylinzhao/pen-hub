#!/bin/bash
# deploy/203/apply-local.sh — put one release of pen-hub on the home server, under
# launchd, from a clone of the repository on that machine.
#
#   deploy/203/apply-local.sh stage            releases/<sha> of origin/main, unpacked, with its venv
#   deploy/203/apply-local.sh apply ENV_FILE   stage; then the environment file, the certificate
#                                              set, `current`, and both services restarted
#   deploy/203/apply-local.sh rollback SHA     `current` back to releases/SHA, both services restarted
#
# These are the steps of apply.sh.template, run where the services run instead of
# through Hermes, without the two downloads: the bundle is `git archive` of
# origin/main in the clone (CLONE, ~/src/pen-hub by default), and the environment
# file is one already on this machine (scripts/make_203_env.sh makes it on the
# development Mac). Only what is pushed to main ships: the tree comes out of the
# fetched ref, never out of the working directory.
#
# Every step can be run again. A bundle that is the archive of that commit and a
# release that has its venv are left alone, and an environment file that is
# already the one on the server is not written again. Both services are restarted
# on every `apply` and `rollback`. Old releases are not removed. Everything lives
# under ~/pen-hub. No value of the environment file is printed.
set -euo pipefail
export LC_ALL=C
R=$HOME/pen-hub; CLONE=${CLONE:-$HOME/src/pen-hub}; CERTS=$R/shared/data/revival-certs
UID_=$(id -u)
export PATH=$HOME/.local/bin:$PATH
FULL=; SHA=; REL=

usage() {
  echo "usage: apply-local.sh stage | apply ENV_FILE | rollback SHA" >&2
  exit 64
}

stage() {
  mkdir -p $R/releases $R/incoming $R/shared/data $R/shared/models $R/shared/certs $R/shared/logs
  git -C "$CLONE" fetch --quiet origin main
  FULL=$(git -C "$CLONE" rev-parse origin/main); SHA=${FULL:0:12}
  REL=$R/releases/$SHA; BUNDLE=$R/incoming/pen-hub-$SHA.tar.gz
  # git archive names the commit in the tar it writes, so this tells a bundle of
  # another commit apart, whatever its name says.
  archived() { gunzip -c "$BUNDLE" 2>/dev/null | git -C "$CLONE" get-tar-commit-id 2>/dev/null || true; }
  if [ "$(archived)" != "$FULL" ]; then
    git -C "$CLONE" archive --format=tar.gz -o $BUNDLE.new origin/main && mv -f $BUNDLE.new $BUNDLE
  fi
  [ "$(archived)" = "$FULL" ] || { echo "the bundle is not the archive of $FULL"; exit 4; }
  echo "bundle pen-hub-$SHA.tar.gz: sha256 $(shasum -a 256 $BUNDLE | cut -c1-12), $(stat -f '%z bytes' $BUNDLE), the archive of origin/main"
  if [ ! -x $REL/.venv/bin/python ]; then
    [ "$(readlink $R/current 2>/dev/null || echo none)" != "$REL" ] || {
      echo "$REL is the running release and has no venv"; exit 3; }
    rm -rf $REL; mkdir -p $REL
    tar -xzf $BUNDLE -C $REL
    (cd $REL && uv sync --frozen -q)
  fi
  [ -x $REL/.venv/bin/python ] || { echo "uv sync did not make a venv in $REL"; exit 5; }
  echo "release $REL: $($REL/.venv/bin/python -c 'import sys; print("python %d.%d.%d" % sys.version_info[:3], end="")'), pen_hub from"
  echo "  $($REL/.venv/bin/python -c 'import os, pen_hub; print(os.path.dirname(os.path.dirname(os.path.abspath(pen_hub.__file__))))')"
}

# What the environment file holds, by name and by yes or no. Exit 8 when a name
# is missing, empty or there twice, when a line the server already has is not in
# the new file with the same value (the token, the Hermes key and the owner's
# hash are the pen's and the owner's: they do not change with a release), or when
# the owner's hash is not one.
check_env() {
  "$REL/.venv/bin/python" - "$1" $R/shared/env <<'PY'
import subprocess
import sys
from collections import Counter
from pathlib import Path

from pen_hub.config import settings_from_env
from pen_hub.owner import is_a_hash

REQUIRED = [
    "HF_ENDPOINT",
    "PEN_HUB_API_TOKEN",
    "PEN_HUB_FALLBACK_API_KEY",
    "PEN_HUB_FALLBACK_BASE_URL",
    "PEN_HUB_HERMES_API_KEY",
    "PEN_HUB_HERMES_BASE_URL",
    "PEN_HUB_HERMES_MODEL",
    "PEN_HUB_HTTP_PORT",
    "PEN_HUB_OWNER_PASSWORD_HASH",
    "PEN_HUB_WSA_API_KEY",
]


def names_of(path: Path) -> list[str]:
    """The name on every line of the file that defines one."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line.split("=", 1)[0] for line in lines if "=" in line and not line.startswith("#")]


def shell_env(path: Path) -> dict[str, str]:
    """The settings the file defines, each as run-service.sh sources it: name to
    value. The shell's own environment is left out."""
    done = subprocess.run(
        ["sh", "-c", 'set -a; . "$1"; env -0', "sh", str(path)], capture_output=True, check=True
    )
    whole = {}
    for entry in done.stdout.decode("utf-8").split("\0"):
        if "=" in entry:
            name, _, value = entry.partition("=")
            whole[name] = value
    return {name: whole[name] for name in names_of(path) if name in whole}


new_path, old_path = Path(sys.argv[1]), Path(sys.argv[2])
new = shell_env(new_path)
counts = Counter(names_of(new_path))
problems = []
for name in REQUIRED:
    if counts.get(name, 0) != 1:
        problems.append(f"{name}: {counts.get(name, 0)} lines, wanted 1")
    elif not new.get(name, "").strip():
        problems.append(f"{name} is empty")
if old_path.exists():
    old = shell_env(old_path)
    kept = True
    for name, value in old.items():
        if new.get(name) != value:
            kept = False
            problems.append(f"{name} is not what the server has")
    print(f"the server's file has {len(old)} settings, all in the new file with the same value: "
          f"{'yes' if kept else 'no'}")
settings = settings_from_env(new)
fallback = bool(settings.fallback_base_url.strip() and settings.fallback_api_key.strip())
print(f"the new file has {len(counts)} settings: {' '.join(sorted(counts))}")
print(f"Hermes key set: {'yes' if settings.hermes_api_key else 'no'}; "
      f"token set: {'yes' if settings.api_token else 'no'}; "
      f"owner's hash is one: {'yes' if is_a_hash(settings.owner_password_hash) else 'no'}; "
      f"fallback enabled (base URL and key both set): {'yes' if fallback else 'no'}; "
      f"search key set: {'yes' if settings.wsa_api_key else 'no'}")
if not is_a_hash(settings.owner_password_hash):
    problems.append("PEN_HUB_OWNER_PASSWORD_HASH is not a hash as python -m pen_hub.owner_hash prints one")
for problem in problems:
    print(f"  problem: {problem}")
sys.exit(8 if problems else 0)
PY
}

# Both services, unloaded and loaded again the way launchd does it at login, with
# the plists of the release `current` points at. `before` names the release to go
# back to when one of them will not come up.
restart() {
  mkdir -p $HOME/Library/LaunchAgents
  for svc in hub gateway; do
    LABEL=com.zhaoliang.pen-hub.$svc; PLIST=$HOME/Library/LaunchAgents/$LABEL.plist
    # launchd finds no path while __HOME__ is in the plist.
    sed "s|__HOME__|$HOME|g" $R/current/deploy/203/$LABEL.plist >$PLIST.new && mv -f $PLIST.new $PLIST
    grep -q __HOME__ $PLIST && { echo "__HOME__ is still in $PLIST"; exit 7; }
    launchctl bootout gui/$UID_/$LABEL 2>/dev/null || true
    # bootout returns before launchd has let the service go, and a bootstrap that
    # comes too soon fails with exit 5 (measured 2026-12-14 01:50: twice in a row).
    n=0; while launchctl print gui/$UID_/$LABEL >/dev/null 2>&1 && [ $n -lt 15 ]; do
      sleep 1; n=$((n + 1))
    done
    n=0; until launchctl bootstrap gui/$UID_ $PLIST 2>/dev/null; do
      n=$((n + 1)); [ $n -lt 5 ] || {
        echo "bootstrap $LABEL failed $n times ($svc is down; go back: $0 rollback $before)"; exit 7; }
      sleep 2
    done
  done
}

# The hub loads the speech model before it listens; on the server that took 4 to
# 10 s. Answers 1 when it has said nothing in a minute.
wait_for_hub() {
  n=0; until [ -n "$(curl -s -m 2 http://127.0.0.1:8790/healthz)" ] || [ $n -ge 60 ]; do
    sleep 1; n=$((n + 1))
  done
  [ "$n" -lt 60 ] || return 1
  echo "hub answered /healthz after ${n} s: $(curl -s -m 4 http://127.0.0.1:8790/healthz)"
}

# After both services were started on a release: the hub up, or what it said.
hub_up_or_back() {
  wait_for_hub && return
  echo "the hub said nothing on /healthz in 60 s. The last lines of its log:"
  tail -6 $R/shared/logs/hub.log 2>/dev/null | cut -c1-200
  echo "go back: $0 rollback $before"
  exit 9
}

fingerprint() { openssl x509 -in "$1" -noout -fingerprint -sha256 2>/dev/null | sed 's/^.*=//'; }

case "${1:-}" in
  stage)
    stage ;;
  apply)
    [ -n "${2:-}" ] || usage
    stage
    [ -r "$2" ] || { echo "no environment file at $2"; exit 2; }
    check_env "$2"
    if cmp -s "$2" $R/shared/env; then
      echo "environment file: already the one on the server, $(stat -f '%Sp %z bytes' $R/shared/env)"
    else
      install -m 600 "$2" $R/shared/env.new && mv -f $R/shared/env.new $R/shared/env
      echo "environment file: written, $(stat -f '%Sp %z bytes' $R/shared/env)"
    fi
    before=$(readlink $R/current 2>/dev/null | sed 's|.*/||' || echo none)
    root_before=$(fingerprint $CERTS/revival_root_ca.pem)
    leaf_before=$(shasum -a 256 $CERTS/server_cert.pem 2>/dev/null | cut -d' ' -f1)
    # The gateway's certificate set is made once and kept; its root CA is what the
    # pen is given. Without --force the root CA is never made again. Run from
    # ~/pen-hub/shared, where the gateway reads it (data/revival-certs).
    ( set -a; . $R/shared/env; set +a
      cd $R/shared && "$REL/.venv/bin/python" -m pen_hub.revival --make-certs --ip 192.168.50.203 >/dev/null ) \
      || { echo "the certificate set could not be made"; exit 6; }
    root_after=$(fingerprint $CERTS/revival_root_ca.pem)
    [ -z "$root_before" ] || [ "$root_before" = "$root_after" ] || {
      echo "the root CA changed; the pen must be given the new one"; exit 6; }
    echo "certs in $CERTS: $(ls $CERTS | tr '\n' ' ')"
    echo "root CA ${root_before:+kept from before, }sha256 $root_after"
    if [ -n "$leaf_before" ] && [ "$leaf_before" != "$(shasum -a 256 $CERTS/server_cert.pem | cut -d' ' -f1)" ]; then
      echo "the server certificate was signed again under the same root CA (an address of this machine was added)"
    fi
    ln -sfn $REL $R/current
    restart
    echo "release $SHA installed (was $before)"
    hub_up_or_back
    sh $R/current/deploy/203/status.sh ;;
  rollback)
    [[ "${2:-}" =~ ^[0-9a-f]{12}$ ]] || {
      echo "rollback takes the twelve characters a release is named by"; exit 64; }
    REL=$R/releases/$2
    [ -x $REL/.venv/bin/python ] || { echo "no release $2 in $R/releases"; exit 2; }
    before=$(readlink $R/current 2>/dev/null | sed 's|.*/||' || echo none)
    ln -sfn $REL $R/current
    restart
    echo "release $2 installed (was $before)"
    hub_up_or_back
    sh $R/current/deploy/203/status.sh ;;
  *)
    usage ;;
esac
