#!/bin/bash
# deploy/203/apply-local.sh — put one commit of pen-hub on the home server, under
# launchd, from a clone of the repository on that machine.
#
#   deploy/203/apply-local.sh fetch                origin/main into the clone (CLONE, ~/src/pen-hub)
#   deploy/203/apply-local.sh stage SHA            releases/<sha>: the commit's tree as a bundle,
#                                                   unpacked and synced, marked once the install
#                                                   is verified
#   deploy/203/apply-local.sh apply ENV_FILE SHA   stage; then a private backup of what runs now,
#                                                   the environment file, the certificate set,
#                                                   `current`, both services restarted, and
#                                                   all of it verified
#   deploy/203/apply-local.sh rollback [SHA]       the newest backup's environment file, plists and
#                                                   certificates back; `current` to SHA, or to the
#                                                   release the backup was taken before; both
#                                                   services restarted; verified
#   deploy/203/apply-local.sh backup               what runs now, kept before anything is changed:
#                                                   the environment file, the two plists, the
#                                                   certificate set, where `current` points
#   deploy/203/apply-local.sh verify [SHA]        whether the switch holds now, read-only: the release
#                                                   `current` names unless SHA is given
#   deploy/203/apply-local.sh status               deploy/203/status.sh
#
# These are the steps of apply.sh.template, run where the services run instead of
# through Hermes, without the two downloads: the bundle is `git archive` of the
# commit, and the environment file is one already on this machine.
#
# `apply` switches to the commit it is named, never to whatever main is by then:
# the commit must be on origin/main (only what is pushed ships), and a rehearsal
# names the same commit. Nothing is fetched here except by `fetch`.
#
# A release counts as staged only when a mark inside it names the commit and it
# was written after `uv sync --frozen`, `uv pip check` and an import of pen_hub
# from that release all passed: a `.venv` left by an interrupted sync is not one.
# Every step can be run again. The services are restarted on every `apply` and
# `rollback`, and nothing else on the machine is touched: changes stay under
# ~/pen-hub and in the two com.zhaoliang.pen-hub LaunchAgents.
#
# What a finished switch is (verify): the hub's /healthz answers HTTP 200; the
# gateway answers its probe and its TLS door verifies against the gateway's own
# root CA; both LaunchAgents are running the release `current` names; and the
# root CA is the one there was before. /healthz is 200 with Hermes down too (its
# `hermes` field says "ok" when Hermes or the fallback is reachable): whether the
# brain answers is proven by a question, on a rehearsal instance of the release.
#
# Backups, with the environment file and the certificate keys in them, are mode
# 700 under ~/pen-hub/shared/backups. No value of the environment file is printed.
set -euo pipefail
export LC_ALL=C
R=$HOME/pen-hub; CLONE=${CLONE:-$HOME/src/pen-hub}; CERTS=$R/shared/data/revival-certs
BACKUPS=$R/shared/backups; AGENTS=$HOME/Library/LaunchAgents
UID_=$(id -u)
export PATH=$HOME/.local/bin:$PATH
FULL=; SHA=; REL=; EXPECT=; BK=

usage() {
  sed -n '/^#   deploy\/203\/apply-local.sh/,/^#$/p' "$0" | sed 's/^#//' >&2
  exit 64
}

# The commit named: twelve hexadecimal characters or more, and on origin/main.
resolve() {
  [[ "${1:-}" =~ ^[0-9a-f]{12,40}$ ]] || {
    echo "name a commit by twelve hexadecimal characters of it, or more"; exit 64; }
  FULL=$(git -C "$CLONE" rev-parse --verify --quiet "$1^{commit}") || {
    echo "$1 is not in $CLONE (deploy/203/apply-local.sh fetch)"; exit 2; }
  SHA=${FULL:0:12}; REL=$R/releases/$SHA
  git -C "$CLONE" merge-base --is-ancestor "$FULL" origin/main || {
    echo "$SHA is not on origin/main: only what is pushed to main ships"; exit 2; }
}

usable() { [ -x $REL/.venv/bin/python ] && [ "$(cat $REL/.pen-hub-release 2>/dev/null)" = "$1" ]; }

# The install verified, then the mark that says so.
mark() {
  uv pip check --python $REL/.venv/bin/python >/dev/null || {
    echo "the install in $REL is not whole (uv pip check)"; exit 5; }
  from=$("$REL/.venv/bin/python" -c 'import os, pen_hub; print(os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(pen_hub.__file__)))))')
  [ "$from" = "$REL/src" ] || { echo "pen_hub in $REL does not come from $REL/src but from $from"; exit 5; }
  echo "$FULL" > $REL/.pen-hub-release
}

stage() {
  resolve "$1"
  mkdir -p $R/releases $R/incoming $R/shared/data $R/shared/models $R/shared/certs $R/shared/logs
  BUNDLE=$R/incoming/pen-hub-$SHA.tar.gz
  # git archive names the commit in the tar it writes, so this tells a bundle of
  # another commit apart, whatever its name says.
  archived() { gunzip -c "$BUNDLE" 2>/dev/null | git -C "$CLONE" get-tar-commit-id 2>/dev/null || true; }
  if [ "$(archived)" != "$FULL" ]; then
    git -C "$CLONE" archive --format=tar.gz -o $BUNDLE.new "$FULL" && mv -f $BUNDLE.new $BUNDLE
  fi
  [ "$(archived)" = "$FULL" ] || { echo "the bundle is not the archive of $FULL"; exit 4; }
  echo "bundle pen-hub-$SHA.tar.gz: sha256 $(shasum -a 256 $BUNDLE | cut -c1-12), $(stat -f '%z bytes' $BUNDLE), the archive of $SHA"
  if usable "$FULL"; then
    echo "release $REL: staged before and whole; left alone"
  elif [ -e $REL ] && [ "$(readlink $R/current 2>/dev/null || echo none)" = "$REL" ]; then
    # The release the services run from, without a mark (staged by an earlier
    # version of this script): it is not taken away under them. It is marked
    # only when its files are the commit's and its install is whole.
    echo "release $REL runs now and has no mark: checking it where it is"
    scratch=$(mktemp -d $R/incoming/unpacked-XXXXXX)
    tar -xzf $BUNDLE -C "$scratch"
    same=yes
    while IFS= read -r path; do
      cmp -s "$scratch/$path" "$REL/$path" || { echo "  differs from the commit: $path"; same=no; }
    done < <(cd "$scratch" && find . -type f | sed 's|^\./||')
    rm -rf "$scratch"
    [ "$same" = yes ] || { echo "the running release is not $SHA as committed; nothing was changed"; exit 3; }
    mark
    echo "release $REL: the commit's files, the install whole; marked"
  else
    rm -rf $REL; mkdir -p $REL
    tar -xzf $BUNDLE -C $REL
    (cd $REL && uv sync --frozen -q)
    mark
    echo "release $REL: unpacked, uv sync --frozen, uv pip check and the import of pen_hub passed; marked"
  fi
  echo "  $($REL/.venv/bin/python -c 'import sys; print("python %d.%d.%d" % sys.version_info[:3], end="")')"
}

# What the environment file holds, by name and by yes or no. Exit 8 when a name
# is missing, empty or there twice, when a setting the server already has is not
# in the new file with the same value (the token, the Hermes key and the owner's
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
          f"{'yes' if kept else 'no'}: {' '.join(sorted(old))}")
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

# What runs now, kept before anything is changed: the environment file, the two
# plists, the certificate set with its keys, and where `current` points.
backup() {
  BK=$BACKUPS/$(date '+%Y%m%d-%H%M%S')-before-$1
  mkdir -p $BACKUPS $BK/certs
  chmod 700 $BACKUPS $BK
  cp -p $R/shared/env $BK/env
  cp -p $AGENTS/com.zhaoliang.pen-hub.hub.plist $AGENTS/com.zhaoliang.pen-hub.gateway.plist $BK/
  cp -pR $CERTS/. $BK/certs/
  readlink $R/current > $BK/current
  chmod 600 $BK/env   # the directory is 700; the certificate files keep the modes they have
  echo "current points at $(cat $BK/current); backup of it all in $BK"
}

# Both services, unloaded and loaded again the way launchd does it at login, with
# the plists of the release `current` points at.
restart() {
  for svc in hub gateway; do
    LABEL=com.zhaoliang.pen-hub.$svc; PLIST=$AGENTS/$LABEL.plist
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
        echo "bootstrap $LABEL failed $n times ($svc is down: deploy/203/apply-local.sh rollback)"; exit 7; }
      sleep 2
    done
  done
}

code() { curl -s -m 4 -o /dev/null -w '%{http_code}' "$1" 2>/dev/null || true; }
fingerprint() { openssl x509 -in "$1" -noout -fingerprint -sha256 2>/dev/null | sed 's/^.*=//'; }
tails() {
  for svc in hub gateway; do
    echo "--- $svc.log, the last lines"; tail -5 $R/shared/logs/$svc.log 2>/dev/null | cut -c1-200
  done
}

# Whether the switch holds, line by line. Exit 9 when a line does not, with the
# way back named.
verify() {
  bad=""
  n=0; until [ "$(code http://127.0.0.1:8790/healthz)" = 200 ] || [ $n -ge 60 ]; do
    sleep 1; n=$((n + 1))
  done
  health=$(curl -s -m 4 http://127.0.0.1:8790/healthz || true)
  if [ "$n" -lt 60 ]; then
    echo "hub /healthz: HTTP 200 after ${n} s, $health"
    case $health in *'"hermes": "ok"'*) ;; *) bad="$bad hermes-field"; echo "  the hermes field is not ok: the brain was not reached from this hub";; esac
  else
    bad="$bad hub-healthz"; echo "hub /healthz: no HTTP 200 in 60 s (last: $health)"
  fi
  n=0; until [ "$(code http://127.0.0.1/tr/wifi/test.do)" = 204 ] || [ $n -ge 30 ]; do
    sleep 1; n=$((n + 1))
  done
  if [ "$n" -lt 30 ]; then echo "gateway probe /tr/wifi/test.do: HTTP 204 after ${n} s"
  else bad="$bad gateway-probe"; echo "gateway probe /tr/wifi/test.do: no HTTP 204 in 30 s"; fi
  tls=$(curl -s -m 6 --cacert $CERTS/revival_root_ca.pem -o /dev/null -w '%{http_code}' https://127.0.0.1:8783/health 2>/dev/null || true)
  if [ "$tls" = 200 ]; then echo "gateway TLS :8783/health with the root CA: HTTP 200"
  else bad="$bad gateway-tls"; echo "gateway TLS :8783/health with the root CA: HTTP ${tls:-none}"; fi
  # A service's command line names the framework's Python, not the release; what
  # it loaded does: its compiled modules are mapped from the release's own venv.
  for svc in hub gateway; do
    LABEL=com.zhaoliang.pen-hub.$svc
    line=$(launchctl print gui/$UID_/$LABEL 2>/dev/null || true)
    pid=$(printf '%s\n' "$line" | sed -n 's/^.*pid = \([0-9][0-9]*\)$/\1/p' | head -1)
    state=$(printf '%s\n' "$line" | sed -n 's/^.*state = \(.*\)$/\1/p' | head -1)
    from=0
    if [ -n "$pid" ]; then from=$(lsof -p "$pid" 2>/dev/null | grep -c "/releases/$EXPECT/" || true); fi
    runs=no
    if [ -n "$pid" ] && [ "$state" = running ] && [ "$from" -gt 0 ]; then runs=yes; fi
    echo "launchd $LABEL: $state, pid ${pid:-none}, $from files mapped from releases/$EXPECT: $runs"
    [ "$runs" = yes ] || bad="$bad launchd-$svc"
  done
  after=$(fingerprint $CERTS/revival_root_ca.pem)
  echo "root CA sha256 ${ROOT_BEFORE:+$ROOT_BEFORE, }now $after"
  [ -z "${ROOT_BEFORE:-}" ] || [ "$ROOT_BEFORE" = "$after" ] || bad="$bad root-ca"
  if [ -n "$bad" ]; then
    echo "THE SWITCH DOES NOT HOLD:$bad"
    tails
    echo "go back: $0 rollback${BK:+ (the backup is $BK)}"
    exit 9
  fi
  echo "listening: $(lsof -nP -iTCP -sTCP:LISTEN 2>/dev/null | awk '{print $9}' | grep -E ':(80|443|8766|8780|8783|8790)$' | sort -u | tr '\n' ' ') udp: $(lsof -nP -iUDP 2>/dev/null | awk '{print $9}' | grep -E ':8767$' | sort -u | tr '\n' ' ')"
}

case "${1:-}" in
  fetch)
    git -C "$CLONE" fetch --quiet origin main
    echo "origin/main is $(git -C "$CLONE" rev-parse --short=12 origin/main)" ;;
  stage)
    stage "${2:-}" ;;
  apply)
    [ $# -eq 3 ] || usage
    ENV_SRC=$2
    stage "$3"
    [ -r "$ENV_SRC" ] || { echo "no environment file at $ENV_SRC"; exit 2; }
    check_env "$ENV_SRC"
    before=$(basename "$(readlink $R/current 2>/dev/null)" 2>/dev/null || echo none)
    [ -x $R/releases/$before/.venv/bin/python ] || {
      echo "the release that runs, $before, has no venv to go back to: nothing was changed"; exit 3; }
    backup "$before"
    ROOT_BEFORE=$(fingerprint $CERTS/revival_root_ca.pem)
    if cmp -s "$ENV_SRC" $R/shared/env; then
      echo "environment file: already the one on the server, $(stat -f '%Sp %z bytes' $R/shared/env)"
    else
      install -m 600 "$ENV_SRC" $R/shared/env.new && mv -f $R/shared/env.new $R/shared/env
      echo "environment file: written, $(stat -f '%Sp %z bytes' $R/shared/env)"
    fi
    # The gateway's certificate set is made once and kept; its root CA is what the
    # pen is given. Without --force the root CA is never made again. Run from
    # ~/pen-hub/shared, where the gateway reads it (data/revival-certs).
    ( set -a; . $R/shared/env; set +a
      cd $R/shared && "$REL/.venv/bin/python" -m pen_hub.revival --make-certs --ip 192.168.50.203 >/dev/null ) \
      || { echo "the certificate set could not be made: the backup's set and environment file are put back"
           cp -pR $BK/certs/. $CERTS/; cp -p $BK/env $R/shared/env; exit 6; }
    if [ -n "$ROOT_BEFORE" ] && [ "$ROOT_BEFORE" != "$(fingerprint $CERTS/revival_root_ca.pem)" ]; then
      echo "the root CA changed: the backup's set and environment file are put back, nothing else was changed"
      cp -pR $BK/certs/. $CERTS/; cp -p $BK/env $R/shared/env; exit 6
    fi
    echo "certs in $CERTS: $(ls $CERTS | tr '\n' ' ')"
    leaf_before=$(shasum -a 256 $BK/certs/server_cert.pem 2>/dev/null | cut -d' ' -f1)
    if [ -n "$leaf_before" ] && [ "$leaf_before" != "$(shasum -a 256 $CERTS/server_cert.pem | cut -d' ' -f1)" ]; then
      echo "the server certificate was signed again under the same root CA (an address of this machine was added)"
    fi
    ln -sfn $REL $R/current
    restart
    echo "release $SHA installed (was $before)"
    EXPECT=$SHA verify
    sh $R/current/deploy/203/status.sh ;;
  rollback)
    BK=$(ls -d $BACKUPS/*/ 2>/dev/null | tail -1); BK=${BK%/}
    [ -n "$BK" ] && [ -d "$BK" ] || { echo "no backup under $BACKUPS: nothing to restore from"; exit 2; }
    before=$(basename "$(readlink $R/current 2>/dev/null)" 2>/dev/null || echo none)
    target=${2:-$(basename "$(cat $BK/current 2>/dev/null)")}
    [[ "$target" =~ ^[0-9a-f]{12}$ ]] || { echo "the backup does not say which release ran before it"; exit 2; }
    [ -x $R/releases/$target/.venv/bin/python ] || { echo "no release $target to go back to"; exit 2; }
    if [ -f $BK/env ]; then
      install -m 600 $BK/env $R/shared/env
      echo "environment file: the backup's back, $(stat -f '%Sp %z bytes' $R/shared/env)"
    fi
    for plist in $BK/*.plist; do
      if [ -e "$plist" ]; then cp -p "$plist" $AGENTS/; fi
    done
    if [ -n "$(ls $BK/certs 2>/dev/null)" ]; then
      cp -pR $BK/certs/. $CERTS/
      echo "certificate set: the backup's back"
    fi
    ln -sfn $R/releases/$target $R/current
    ROOT_BEFORE=$(fingerprint $CERTS/revival_root_ca.pem)
    restart
    echo "release $target installed (was $before), from $BK"
    EXPECT=$target verify
    sh $R/current/deploy/203/status.sh ;;
  backup)
    [ -z "${2:-}" ] || { echo "backup takes the release that runs now; it names it itself"; exit 64; }
    backup "$(basename "$(readlink $R/current 2>/dev/null)" 2>/dev/null || echo none)" ;;
  verify)
    EXPECT=${2:-$(basename "$(readlink $R/current 2>/dev/null)" 2>/dev/null || echo none)}
    verify
    echo "the switch to $EXPECT holds ($(date '+%F %T'))" ;;
  status)
    sh $R/current/deploy/203/status.sh ;;
  *)
    usage ;;
esac
