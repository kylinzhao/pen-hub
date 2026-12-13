#!/bin/bash
# revive_tr205.sh — point the Sogou TR205 pen's factory cloud at a revival gateway.
#
# The result is the same as upstream's `pen_revival_ctl.py --enable-lan <ip>`:
# the discontinued Sogou hostnames go to the gateway through /etc/hosts, and
# the gateway's root CA joins the pen's trust store. Only the transport
# differs: the files travel over Wi-Fi (a tftp get from the pen, see
# push_tr205.sh), because `adb push` is not trusted on this pen.
#
#   status                              what the pen points at now (read-only)
#   stage --certs <dir> --host <ip>     build the files, put them in the pen's RAM, verify
#   install --certs <dir> --host <ip>   stage, then back up and replace the system files
#   remove                              put the factory files back
#
# <dir> is the `certs/` directory of the gateway that will serve the pen
# (revival_root_ca.pem and ca_hashes.json): the CA installed here has to be
# the one that machine serves with.
#
# Nothing is replaced unless the pen's /etc/hosts and CA bundle are still the
# factory files (checked against backups/rootfs_etc.tar.gz). The factory
# copies are also kept on the pen, in /userdata/vibewand/factory_net_bak.
set -u

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
ROOT=/Users/zhaoliang/guazi/work/sogou-wand
PUSH="$ROOT/tools/push_tr205.sh"
FACTORY_TGZ="$ROOT/backups/rootfs_etc.tar.gz"

HOSTS_BEGIN="# BEGIN VIBEWAND SOGOU REVIVAL"
HOSTS_END="# END VIBEWAND SOGOU REVIVAL"
CA_BEGIN="# BEGIN VIBEWAND REVIVAL CA"
CA_END="# END VIBEWAND REVIVAL CA"
# The hostnames the factory app has compiled in, as listed by upstream's
# pen_revival_ctl.py and by `grep -a -o` over /oem/bin/dicpen.
DOMAINS="tr.teemo.cn test01.tr.teemo.cn api.zhiyin.sogou.com dict.thanos.sogou dict.pre.thanos.sogou test01.iot.sogou.com"

PEN_HOSTS=/etc/hosts
PEN_BUNDLE=/etc/ssl/certs/ca-certificates.crt
PEN_CERTS_DIR=/etc/ssl/certs
PEN_BAK=/userdata/vibewand/factory_net_bak
PEN_STAGE=/tmp/revival_stage

log() { echo "[$(date '+%H:%M:%S')] $*"; }
die() { echo "$*" >&2; exit 1; }
# Every adb call reads nothing from stdin; the pen's shell echoes nothing here.
sh_() { "$ADB" -s "$SERIAL" shell "$@" </dev/null 2>&1 | tr -d '\r'; }
need_pen() {
  "$ADB" devices </dev/null | grep -qE "^${SERIAL}[[:space:]]+device" || die "the pen is not on adb"
}
need_tftp() {
  lsof -nP -iUDP:9069 2>/dev/null | grep -q . || die "start tools/tr205_tftp_server.py first"
}
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
pen_sha() { sh_ "sha256sum $1" | head -1 | cut -d' ' -f1; }
ends_with_newline() { [ "$(tail -c1 "$1" | od -An -c | tr -d ' ')" = "\n" ]; }
valid_ip() { echo "$1" | grep -Eq '^[0-9]{1,3}(\.[0-9]{1,3}){3}$'; }

read_certs() {
  local dir="${1:?--certs <dir> is required}"
  [ -f "$dir/revival_root_ca.pem" ] || die "no $dir/revival_root_ca.pem"
  [ -f "$dir/ca_hashes.json" ] || die "no $dir/ca_hashes.json"
  CA_TEXT=$(tr -d '\r' < "$dir/revival_root_ca.pem")
  case "$CA_TEXT" in *"BEGIN CERTIFICATE"*) ;; *) die "$dir/revival_root_ca.pem is not a certificate" ;; esac
  CAPATH_FILES=$(python3 -I -c 'import json,sys; print(" ".join(json.load(open(sys.argv[1]))["capath_files"]))' "$dir/ca_hashes.json")
  [ -n "$CAPATH_FILES" ] || die "$dir/ca_hashes.json lists no capath_files"
}

# The factory files from the verified backup, the base of everything built here.
factory_base() {
  mkdir -p "$WORK/factory"
  tar -xzf "$FACTORY_TGZ" -C "$WORK/factory" etc/hosts etc/ssl/certs/ca-certificates.crt 2>/dev/null \
    || die "cannot read the factory files from $FACTORY_TGZ"
}

# Build the files the pen will receive into $WORK/new from the factory ones,
# so a rerun never stacks a second block.
build_new() {
  local name
  mkdir -p "$WORK/new"
  cat "$WORK/factory/etc/hosts" > "$WORK/new/hosts"
  ends_with_newline "$WORK/new/hosts" || echo >> "$WORK/new/hosts"
  { echo "$HOSTS_BEGIN"; for name in $DOMAINS; do echo "$1 $name"; done; echo "$HOSTS_END"; } >> "$WORK/new/hosts"
  cp "$WORK/factory/etc/ssl/certs/ca-certificates.crt" "$WORK/new/ca-certificates.crt"
  ends_with_newline "$WORK/new/ca-certificates.crt" || echo >> "$WORK/new/ca-certificates.crt"
  { echo "$CA_BEGIN"; echo "$CA_TEXT"; echo "$CA_END"; } >> "$WORK/new/ca-certificates.crt"
  for name in $CAPATH_FILES; do printf '%s\n' "$CA_TEXT" > "$WORK/new/$name"; done
}

# The pen's two files must be the factory ones or already carry a revival block.
check_pen_state() {
  local file want have
  for file in "etc/hosts:$HOSTS_BEGIN" "etc/ssl/certs/ca-certificates.crt:$CA_BEGIN"; do
    want=$(sha "$WORK/factory/${file%%:*}")
    have=$(pen_sha "/${file%%:*}")
    [ "$have" = "$want" ] && continue
    [ "$(sh_ "grep -c '${file##*:}' /${file%%:*}" | head -1)" != "0" ] \
      || die "/${file%%:*} on the pen is neither the factory file nor an earlier revival: stop"
  done
}

# The pen does not always pass an exit code back over adb, so the script it
# runs prints this only when it reached its last line.
DONE="REVIVAL-DONE"

cmd_stage() {
  need_pen; need_tftp
  local host="" certs="" f out rc bad=0
  while [ $# -gt 0 ]; do
    case "$1" in
      --host) host="${2:?}"; shift 2 ;;
      --certs) certs="${2:?}"; shift 2 ;;
      *) die "unknown argument $1" ;;
    esac
  done
  valid_ip "$host" || die "--host needs an IPv4 address"
  read_certs "$certs"
  WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
  factory_base; build_new "$host"; check_pen_state
  sh_ "rm -rf $PEN_STAGE && mkdir -p $PEN_STAGE" >/dev/null
  for f in hosts ca-certificates.crt $CAPATH_FILES; do
    out=$(bash "$PUSH" "$WORK/new/$f" "$PEN_STAGE/$f" 644 </dev/null 2>&1); rc=$?
    printf '   %s\n' "$(printf '%s\n' "$out" | tail -1 | sed -E 's/^pushed .* -> //')"
    [ "$rc" -eq 0 ] || die "stage stopped: $f did not go through"
  done
  for f in hosts ca-certificates.crt $CAPATH_FILES; do
    [ "$(pen_sha "$PEN_STAGE/$f")" = "$(sha "$WORK/new/$f")" ] || { echo "   BAD   $f"; bad=$((bad + 1)); }
  done
  log "staged in the pen's RAM ($PEN_STAGE), $bad file(s) differ; nothing in /etc was touched"
  echo "--- the hosts file the pen would get:"
  sed 's/^/   /' "$WORK/new/hosts"
  [ "$bad" -eq 0 ]
}

cmd_install() {
  local host="" certs="" f target bad=0 copies=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --host) host="${2:?}"; shift 2 ;;
      --certs) certs="${2:?}"; shift 2 ;;
      *) shift ;;
    esac
  done
  cmd_stage --certs "$certs" --host "$host" || die "nothing was installed"
  for f in $CAPATH_FILES; do copies+="cp $PEN_STAGE/$f $PEN_CERTS_DIR/$f && chmod 644 $PEN_CERTS_DIR/$f; "; done
  sh_ "set -e; mkdir -p $PEN_BAK
       [ -f $PEN_BAK/hosts ] || cp -a $PEN_HOSTS $PEN_BAK/hosts
       [ -f $PEN_BAK/ca-certificates.crt ] || cp -a $PEN_BUNDLE $PEN_BAK/ca-certificates.crt
       cp $PEN_STAGE/hosts $PEN_HOSTS && chmod 644 $PEN_HOSTS
       cp $PEN_STAGE/ca-certificates.crt $PEN_BUNDLE && chmod 644 $PEN_BUNDLE
       $copies
       sync; echo $DONE" | grep -q "^$DONE$" \
    || die "the pen did not finish the write: the factory copies are in $PEN_BAK; run '$0 remove'"
  for f in hosts ca-certificates.crt $CAPATH_FILES; do
    [ "$f" = hosts ] && target=$PEN_HOSTS || target=$PEN_CERTS_DIR/$f
    [ "$(pen_sha "$target")" = "$(sha "$WORK/new/$f")" ] || { echo "   BAD   $target"; bad=$((bad + 1)); }
  done
  sh_ "rm -rf $PEN_STAGE" >/dev/null
  [ "$bad" -eq 0 ] || die "$bad file(s) differ after the install: run '$0 remove' now"
  log "installed: the six Sogou hostnames go to $host and the gateway's CA is trusted"
  cmd_status
}

cmd_remove() {
  need_pen; need_tftp
  local out rc
  WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
  factory_base
  sh_ "rm -rf $PEN_STAGE && mkdir -p $PEN_STAGE" >/dev/null
  out=$(bash "$PUSH" "$WORK/factory/etc/hosts" "$PEN_STAGE/hosts" 644 </dev/null 2>&1); rc=$?
  [ "$rc" -eq 0 ] || die "could not stage the factory hosts file: $out"
  out=$(bash "$PUSH" "$WORK/factory/etc/ssl/certs/ca-certificates.crt" "$PEN_STAGE/ca-certificates.crt" 644 </dev/null 2>&1); rc=$?
  [ "$rc" -eq 0 ] || die "could not stage the factory CA bundle: $out"
  # The capath copies of our CA are the ones whose text equals the marked block.
  sh_ "set -e
       block=\$(sed -n '/^$CA_BEGIN\$/,/^$CA_END\$/p' $PEN_BUNDLE | sed '1d;\$d')
       want=\$(printf '%s\n' \"\$block\" | sha256sum | cut -c1-64)
       for f in $PEN_CERTS_DIR/*.0; do
         [ \"\$(printf '%s\n' \"\$(cat \$f)\" | sha256sum | cut -c1-64)\" = \"\$want\" ] && rm -f \"\$f\" && echo \"removed \$f\"
       done
       cp $PEN_STAGE/hosts $PEN_HOSTS && chmod 644 $PEN_HOSTS
       cp $PEN_STAGE/ca-certificates.crt $PEN_BUNDLE && chmod 644 $PEN_BUNDLE
       rm -rf $PEN_STAGE; sync; echo $DONE" | grep -v '^$' | sed 's/^/   /'
  [ "$(pen_sha "$PEN_HOSTS")" = "$(sha "$WORK/factory/etc/hosts")" ] || die "/etc/hosts is not the factory file"
  [ "$(pen_sha "$PEN_BUNDLE")" = "$(sha "$WORK/factory/etc/ssl/certs/ca-certificates.crt")" ] || die "the CA bundle is not the factory file"
  log "factory /etc/hosts and CA bundle are back"
}

cmd_status() {
  need_pen
  local probe block
  block=$(sh_ "sed -n '/^$HOSTS_BEGIN\$/,/^$HOSTS_END\$/p' $PEN_HOSTS" | grep -v '^#' | awk '{print $1}' | sort -u | tr '\n' ' ' | sed 's/ $//')
  echo "hosts block     : ${block:-none}"
  echo "CA block        : $(sh_ "grep -c '^$CA_BEGIN\$' $PEN_BUNDLE" | head -1) in the bundle; factory copies on the pen: $(sh_ "ls $PEN_BAK 2>/dev/null" | tr '\n' ' ')"
  echo "root filesystem : $(sh_ "mount" | grep ' / ' | cut -d'(' -f2 | cut -d',' -f1)"
  echo "live checks, the two calls the factory app makes:"
  probe=$(sh_ "curl -s -o /dev/null -w '%{http_code}' --max-time 4 http://test01.iot.sogou.com/tr/wifi/test.do")
  echo "   internet check  -> ${probe:-000}   (204 = a revival gateway answered)"
  probe=$(sh_ "curl -s -o /dev/null -w '%{http_code}' --max-time 6 https://api.zhiyin.sogou.com/api/token/zhiyin")
  echo "   speech cloud    -> ${probe:-000}   (200 = gateway reached and its CA trusted)"
}

case "${1:-}" in
  status) cmd_status ;;
  stage) shift; cmd_stage "$@" ;;
  install) shift; cmd_install "$@" ;;
  remove) cmd_remove ;;
  *) sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
