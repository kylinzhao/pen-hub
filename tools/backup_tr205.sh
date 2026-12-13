#!/bin/bash
# backup_tr205.sh v4 — read-only factory backup of the Sogou TR205 pen.
#
# Transport: USB adb is only used for TINY control commands (it wedges on any
# sustained bulk transfer). All bulk data moves over Wi-Fi with busybox tftp:
#   pen (dd -> chunk file) --tftp put--> Mac (tr205_tftp_server.py, port 9069)
# Every chunk is hash-verified device-side vs locally. Requires:
#   - the TFTP server running on the Mac (tools/tr205_tftp_server.py)
#   - pen Wi-Fi connected, power save off (iw dev wlan0 set power_save off)
# Idempotent: verified parts are skipped on re-run.
set -u

ADB="${ADB:-$HOME/android-sdk/platform-tools/adb}"
SERIAL="${SERIAL:-47834a6b4c257c36}"
BAK="/Users/zhaoliang/guazi/work/sogou-wand/backups"
TFTP_DIR="$BAK/.tftp"
CHUNK_MB="${CHUNK_MB:-16}"
TFTP_PORT="${TFTP_PORT:-9069}"
# measured on this pen: 1400 -> ~128KB/s, 4096 -> ~323KB/s, 8192 -> ~520KB/s (stop-and-wait is RTT bound)
TFTP_BLKSIZE="${TFTP_BLKSIZE:-8192}"
DEV_TMP="/mnt/sdcard/tr205_bak"
REPO="/Users/zhaoliang/guazi/work/sogou-wand"

mkdir -p "$BAK" "$TFTP_DIR"

PEN_IP=$("$ADB" -s "$SERIAL" shell 'ifconfig wlan0 2>/dev/null' | tr -d '\r' | sed -n 's/.*inet addr:\([0-9.]*\).*/\1/p' | head -1)
MAC_IP=$(ipconfig getifaddr en0 2>/dev/null)
[ -z "$PEN_IP" ] && { echo "ERROR: pen has no Wi-Fi IP" >&2; exit 2; }
[ -z "$MAC_IP" ] && { echo "ERROR: cannot determine Mac IP (en0)" >&2; exit 2; }

log() { echo "[$(date '+%H:%M:%S')] $*"; }
sh_() { "$ADB" -s "$SERIAL" shell "$@" 2>&1 | tr -d '\r'; }

log "pen=$PEN_IP mac=$MAC_IP (tftp :$TFTP_PORT)"

# tftp_put <device_path> <plain_name> <size_mb>  -> lands verified at $TFTP_DIR/<plain_name>
tftp_put() {
  local dev_path="$1" name="$2" mb="$3"
  local attempt
  for attempt in 1 2 3; do
    rm -f "$TFTP_DIR/$name" "$TFTP_DIR/$name.part"
    # the Mac's DHCP address can change mid-run (it did once), so look it up every attempt
    MAC_IP=$(ipconfig getifaddr en0 2>/dev/null)
    local out rc waited=0
    out=$("$ADB" -s "$SERIAL" shell "busybox tftp -p -l $dev_path -r $name -b $TFTP_BLKSIZE $MAC_IP $TFTP_PORT; echo tftp-rc=\$?" 2>&1 | tr -d '\r')
    rc=$(printf '%s\n' "$out" | sed -n 's/^.*tftp-rc=\([0-9][0-9]*\).*/\1/p' | tail -1)
    # The server renames <name>.part only after the final block, so an existing
    # file with a matching hash is complete even if the client reported an error
    # (a lost final ACK makes busybox tftp exit non-zero).
    while [ ! -f "$TFTP_DIR/$name" ] && [ "$waited" -lt 8 ]; do sleep 1; waited=$((waited + 1)); done
    if [ ! -f "$TFTP_DIR/$name" ]; then
      log "tftp_put $name: attempt $attempt: no file (client rc=${rc:-none}: $(printf '%s\n' "$out" | grep -v 'tftp-rc' | head -2 | tr '\n' ' '))"
      continue
    fi
    local dhash lhash
    dhash=$(sh_ "sha256sum $dev_path" | cut -d' ' -f1)
    lhash=$(shasum -a 256 "$TFTP_DIR/$name" | cut -d' ' -f1)
    if [ "$dhash" = "$lhash" ]; then
      log "tftp_put $name verified"
      return 0
    fi
    log "tftp_put $name: HASH MISMATCH (attempt $attempt)"
  done
  return 1
}

# verified_pull <device_source> <final_img> <size_mb>
verified_pull() {
  local src="$1" final="$2" total_mb="$3"
  local name; name=$(basename "$final")
  local marker="$BAK/.$name.sha256"
  if [ -f "$final" ] && [ -f "$marker" ] && [ "$(shasum -a 256 "$final" | cut -d' ' -f1)" = "$(cat "$marker")" ]; then
    log "skip $name (already verified)"; return 0
  fi
  rm -f "$final" "$marker"

  local chunk=$CHUNK_MB; [ "$total_mb" -lt "$chunk" ] && chunk=$total_mb
  local n=$(( (total_mb + chunk - 1) / chunk ))
  sh_ "mkdir -p $DEV_TMP" >/dev/null

  local i
  for i in $(seq 0 $((n - 1))); do
    local skip=$((i * chunk))
    local count=$chunk; local rem=$((total_mb - skip)); [ "$rem" -lt "$chunk" ] && count=$rem
    local cname; cname=$(printf '%s.%03d' "$name" "$i")
    local cdev="$DEV_TMP/$cname"
    if [ -f "$TFTP_DIR/$cname.done" ]; then
      log "chunk $cname: already transferred, skip"
    else
      sh_ "dd if=$src of=$cdev bs=1M skip=$skip count=$count 2>/dev/null" >/dev/null
      tftp_put "$cdev" "$cname" "$count" || { sh_ "rm -f $cdev"; log "ABORT: chunk $cname failed"; return 1; }
      mv "$TFTP_DIR/$cname" "$TFTP_DIR/$cname.done"
    fi
    sh_ "rm -f $cdev" >/dev/null
  done

  cat "$TFTP_DIR/$name".*.done > "$final" && rm -f "$TFTP_DIR/$name".*.done
  local lhash dhash
  lhash=$(shasum -a 256 "$final" | cut -d' ' -f1)
  # count= matters for sources larger than the part taken (the first 8MB of the eMMC)
  dhash=$(sh_ "dd if=$src bs=1M count=$total_mb 2>/dev/null | sha256sum" | cut -d' ' -f1)
  if [ "$lhash" != "$dhash" ]; then log "FULL HASH MISMATCH $name"; return 1; fi
  echo "$lhash" > "$marker"
  log "$name verified: $lhash"
  return 0
}

# === battery (SKIP_BATTERY=1 is fine when the channel has just proven itself) ===
ok=1
if [ "${SKIP_BATTERY:-0}" != "1" ]; then
log "=== battery: tftp sizes ==="
sh_ "mkdir -p $DEV_TMP" >/dev/null
for mb in 1 4 16; do
  sh_ "dd if=/dev/urandom of=$DEV_TMP/t$mb.bin bs=1M count=$mb 2>/dev/null" >/dev/null
  if tftp_put "$DEV_TMP/t$mb.bin" "t$mb.bin" "$mb"; then log "battery ${mb}MB: OK"; else log "battery ${mb}MB: FAILED"; ok=0; fi
  sh_ "rm -f $DEV_TMP/t$mb.bin" >/dev/null
  rm -f "$TFTP_DIR/t$mb.bin"
  [ "$ok" = 0 ] && break
done
fi
[ "$ok" = 0 ] && { log "ABORT: tftp battery failed"; exit 3; }

# === partitions ===
dev_size_mb() {
  local pn; pn=$(sh_ "readlink /dev/block/by-name/$1" | tr -d '[:space:]')
  [ -n "$pn" ] || { echo 0; return; }
  local sec; sec=$(sh_ "cat /sys/class/block/$(basename "$pn")/size" | tr -d '[:space:]')
  echo $(( sec / 2048 ))
}
log "=== partitions ==="
# GPT + idbloader live in the first 8MB of the eMMC, outside every by-name partition
verified_pull "/dev/mmcblk1" "$BAK/mmcblk1_gpt_idbloader.img" 8 || { log "ABORT at gpt_idbloader"; exit 3; }
for p in misc uboot trust boot recovery backup oem; do
  mb=$(dev_size_mb "$p"); [ "$mb" -lt 1 ] && { log "p_$p: unknown size, skip"; continue; }
  verified_pull "/dev/block/by-name/$p" "$BAK/p_$p.img" "$mb" || { log "ABORT at p_$p"; exit 3; }
done

log "=== factory dicpen binary ==="
dicpen_bytes=$(sh_ "wc -c < /oem/bin/dicpen" | tr -d ' ')
dicpen_mb=$(( dicpen_bytes / 1048576 + 1 ))
verified_pull "/oem/bin/dicpen" "$BAK/dicpen.factory.bin" "$dicpen_mb" || { log "ABORT at dicpen"; exit 3; }

log "=== config tars ==="
sh_ "mkdir -p $DEV_TMP" >/dev/null
# the pen's busybox tar has no -z (and /etc must be archived from /), so gzip is a separate pipe
sh_ "cd / && tar -cf - /etc 2>/dev/null | gzip > $DEV_TMP/rootfs_etc.tar.gz; tar -cf - /oem/bin/*.sh /oem/etc/sogou 2>/dev/null | gzip > $DEV_TMP/oem_scripts_and_sogou_etc.tar.gz; tar -cf - /userdata/cfg /userdata/system 2>/dev/null | gzip > $DEV_TMP/userdata_cfg_and_state.tar.gz; tar -cf - /userdata 2>/dev/null | gzip > $DEV_TMP/userdata_full.tar.gz; ls -l $DEV_TMP/*.gz"
for arc in rootfs_etc.tar.gz oem_scripts_and_sogou_etc.tar.gz userdata_cfg_and_state.tar.gz userdata_full.tar.gz; do
  tftp_put "$DEV_TMP/$arc" "$arc" 20 || { log "ABORT at $arc"; sh_ "rm -rf $DEV_TMP" >/dev/null; exit 3; }
  mv "$TFTP_DIR/$arc" "$BAK/$arc"
  sh_ "rm -f $DEV_TMP/$arc" >/dev/null
done
sh_ "rm -rf $DEV_TMP" >/dev/null

log "=== partition table text ==="
# fdisk -l prints nothing on this pen, so never rely on it alone
{
  echo "# /proc/partitions"; sh_ 'cat /proc/partitions'
  echo; echo "# /dev/block/by-name"; sh_ 'ls -l /dev/block/by-name'
  echo; echo "# mounts"; sh_ 'mount | grep -E " / | /oem | /userdata | /mnt/sdcard "'
  echo; echo "# fdisk -l /dev/mmcblk1"; sh_ 'fdisk -l /dev/mmcblk1 2>&1'
} > "$BAK/partition_table.txt"

( cd "$BAK" && rm -f SHA256SUMS.txt && shasum -a 256 $(ls -1 | grep -v '^SHA256SUMS\.txt$' | grep -v '^\.' ) > SHA256SUMS.txt )
log "BACKUP COMPLETE"
ls -l "$BAK" | awk 'NR>1{printf "%10s  %s\n", $5, $9}'
