#!/bin/bash
# Fills this batch from the factory files and the gateway's root CA.
#
#   pen-batches/revival-1/make.sh <gateway ipv4> <dir with revival_root_ca.pem and ca_hashes.json>
#
# The same result as upstream's `pen_revival_ctl.py --enable-lan <ip>` and of
# tools/revive_tr205.sh, with their markers: the six Sogou hostnames go to the
# gateway, and its root CA joins the pen's trust store. Everything is built
# again from the factory files, so a rerun never stacks a second block. The
# certificate set comes from the server that serves the pen; pull it with
# deploy/203/probes/i_root_ca.sh.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IP="${1:?the IPv4 address of the gateway}"
CERTS="${2:?a directory holding revival_root_ca.pem and ca_hashes.json}"
# The factory files are in the workspace's backups directory: one level above the
# main checkout, two above a worktree under sogou-wand/.worktrees.
FACTORY="${FACTORY_TGZ:-}"
for candidate in "$HERE/../../../backups/rootfs_etc.tar.gz" "$HERE/../../../../backups/rootfs_etc.tar.gz"; do
  [ -n "$FACTORY" ] || [ -f "$candidate" ] && FACTORY="$candidate"
done
DOMAINS="tr.teemo.cn test01.tr.teemo.cn api.zhiyin.sogou.com dict.thanos.sogou dict.pre.thanos.sogou test01.iot.sogou.com"
WORK="$(mktemp -d -t pen-revival)"
trap 'rm -rf "$WORK"' EXIT

[ -f "$FACTORY" ] || { echo "no factory backup at $FACTORY" >&2; exit 1; }
tar -xzf "$FACTORY" -C "$WORK" etc/hosts etc/ssl/certs/ca-certificates.crt
[ -s "$CERTS/revival_root_ca.pem" ] && grep -q "BEGIN CERTIFICATE" "$CERTS/revival_root_ca.pem" || {
  echo "$CERTS/revival_root_ca.pem is not a certificate" >&2; exit 1; }
names=$(python3 -I -c 'import json,sys; print(" ".join(json.load(open(sys.argv[1]))["capath_files"]))' "$CERTS/ca_hashes.json")
[ -n "$names" ] || { echo "$CERTS/ca_hashes.json lists no capath_files" >&2; exit 1; }

ends_with_newline() { [ "$(tail -c1 "$1" | od -An -c | tr -d ' ')" = "\n" ]; }
{ cat "$WORK/etc/hosts"; ends_with_newline "$WORK/etc/hosts" || echo
  echo "# BEGIN VIBEWAND SOGOU REVIVAL"; for d in $DOMAINS; do echo "$IP $d"; done; echo "# END VIBEWAND SOGOU REVIVAL"
} >"$HERE/hosts"
{ cat "$WORK/etc/ssl/certs/ca-certificates.crt"; ends_with_newline "$WORK/etc/ssl/certs/ca-certificates.crt" || echo
  echo "# BEGIN VIBEWAND REVIVAL CA"; tr -d '\r' <"$CERTS/revival_root_ca.pem"; echo; echo "# END VIBEWAND REVIVAL CA"
} >"$HERE/ca-certificates.crt"
for n in $names; do tr -d '\r' <"$CERTS/revival_root_ca.pem" >"$HERE/$n"; done
{ echo "# file in this directory | path on the pen | mode"
  echo "hosts | /etc/hosts | 644"
  echo "ca-certificates.crt | /etc/ssl/certs/ca-certificates.crt | 644"
  for n in $names; do echo "$n | /etc/ssl/certs/$n | 644"; done
} >"$HERE/manifest"
# A trust file of an earlier root CA, one the new set does not name, is dropped.
for f in "$HERE"/*.0 "$HERE"/*.1; do
  [ -f "$f" ] && ! echo " $names " | grep -q " $(basename "$f") " && rm -f "$f"
done
echo "batch filled for $IP: hosts, ca-certificates.crt and $(echo $names | wc -w | tr -d ' ') trust file(s)"
