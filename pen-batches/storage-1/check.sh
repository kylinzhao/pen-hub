# Runs on the pen with $b holding the staged files in its RAM. Nothing reaches
# flash before all of this passes: the five scripts parse under the pen's own
# ash; each helper on the flash is the one this batch was cut from, or this
# batch's own when it is applied again, so that nobody's newer file is written
# over; the big partition is mounted read-write with room for what moves; no
# recording runs, no song plays and the share server is off, for the move waits
# for none of them; and to_store.sh moves a sample tree in the pen's RAM with
# the pen's own tools — twice, the second time for nothing — and leaves the old
# folders where they are when a copy is not whole.
for f in recorder_once.sh memo_once.sh lib_once.sh lib_play.sh to_store.sh; do
  sh -n "$b/$f" || { echo "$f does not parse under this sh"; exit 1; }
done
U=/userdata/vibewand/unified
while read -r want name; do
  have=$(sha256sum "$U/$name" | cut -c1-64)
  [ "$have" = "$want" ] || [ "$have" = "$(sha256sum "$b/$name" | cut -c1-64)" ] || {
    echo "ANOTHER FILE IS ON THE PEN: $name on the flash is $(echo "$have" | cut -c1-12), neither the one this batch was cut from nor this batch's own"
    exit 1
  }
  echo "on the flash: $name $(echo "$have" | cut -c1-12)"
done <<EOF
a6f15416083f5afa466b68591a429f9ca4fb3cf70f7ddb599e654870e325e9c5  recorder_once.sh
45fd7595a059c7875ff43c1dc73bed03c73c45c22b6201f39768a780e9a64916  memo_once.sh
aff43f13c8957895c07b300e236574a9f4347ca1f85d37370b4fd66685500e6a  lib_once.sh
cadbacedf8b9bbe2b4528e46c5f43bd446957b1b67cb62084da5743ff25f53c0  lib_play.sh
EOF
grep -qE ' /mnt/sdcard [^ ]+ rw(,| )' /proc/mounts || { echo "/mnt/sdcard is not mounted read-write: $(grep ' /mnt/sdcard ' /proc/mounts)"; exit 1; }
free=$(df -k /mnt/sdcard | awk 'NR == 2 { print $4 }')
used_a=$(du -sk /userdata/vibewand/recordings 2>/dev/null | cut -f1)
used_b=$(du -sk /userdata/vibewand/music 2>/dev/null | cut -f1)
need=$(( ${used_a:-0} + ${used_b:-0} + 20480 ))
[ "$free" -ge "$need" ] || { echo "no room on /mnt/sdcard: $free KB free, $need KB needed"; exit 1; }
echo "/mnt/sdcard: $free KB free, $need KB needed"
for name in recordings music; do
  [ -L "/userdata/vibewand/$name" ] || [ -d "/userdata/vibewand/$name" ] || [ ! -e "/userdata/vibewand/$name" ] || { echo "/userdata/vibewand/$name is not a folder"; exit 1; }
done
sh "$U/recorder_once.sh" rec-state | grep -q '"rec":false' || { echo "a recording runs: the move waits for it"; exit 1; }
sh "$U/recorder_once.sh" rec-state | grep -q '"share":{"on":false' || { echo "the share server runs: the move waits for it"; exit 1; }
case "$(sh "$U/lib_once.sh" lib-state)" in
    *'"phase":"playing"'* | *'"phase":"paused"'*) echo "a song plays: the move waits for it"; exit 1 ;;
esac

# The move itself, in RAM, with the pen's own tools.
sample() {   # sample <root>: the two folders as the pen has them, and two more that are nobody's here
  mkdir -p "$1/recordings" "$1/music/incoming/empty" "$1/memos/heard" "$1/other"
  printf 'one recording' >"$1/recordings/a.mp3"
  printf 'a line\n' >"$1/recordings/index.tsv"
  printf 'a part' >"$1/recordings/.memo-1.part"
  printf 'a song' >"$1/music/incoming/aaaabbbb.mp3"
  printf 'a line\n' >"$1/music/library.tsv"
  : >"$1/memos/heard/memo-1"
}
gone() { rm -rf "$w"; }
w=/tmp/pen-batch-ram/to-store
gone
mkdir -p "$w"
sample "$w/old"
if ! out=$(sh "$b/to_store.sh" "$w/old" "$w/new" 2>&1); then echo "the sample move FAILED: $out"; gone; exit 1; fi
[ "$(echo "$out" | grep -c '^STORE-MOVED:')" = 2 ] || { echo "not both folders moved: $out"; gone; exit 1; }
echo "$out"
[ -L "$w/old/recordings" ] && [ -L "$w/old/music" ] || { echo "the old names are not links"; gone; exit 1; }
for f in recordings/a.mp3 recordings/index.tsv recordings/.memo-1.part music/incoming/aaaabbbb.mp3 music/library.tsv; do
  cmp -s "$w/old/$f" "$w/new/$f" || { echo "the link does not find $f whole"; gone; exit 1; }
done
[ -d "$w/new/music/incoming/empty" ] || { echo "an empty folder was not copied"; gone; exit 1; }
{ [ -f "$w/old/memos/heard/memo-1" ] && [ ! -e "$w/new/memos" ] && [ ! -e "$w/new/other" ]; } || { echo "something beside the two was touched"; gone; exit 1; }
if ! out=$(sh "$b/to_store.sh" "$w/old" "$w/new" 2>&1); then echo "the second run FAILED: $out"; gone; exit 1; fi
[ "$(echo "$out" | grep -c '^already a link:')" = 2 ] || { echo "the second run did not leave the links alone: $out"; gone; exit 1; }
echo "$out"
# A copy that is not whole keeps the old folders: a sha256sum that answers another hash under the new name.
sample "$w/old2"
real=$(command -v sha256sum)
mkdir "$w/bin"
printf '#!/bin/sh\ncase "$PWD" in */new2/*) echo "0000000000000000000000000000000000000000000000000000000000000000  $1" ;; *) exec %s "$@" ;; esac\n' "$real" >"$w/bin/sha256sum"
chmod 755 "$w/bin/sha256sum"
if PATH="$w/bin:$PATH" sh "$b/to_store.sh" "$w/old2" "$w/new2" >"$w/out" 2>&1; then echo "a copy that differed was taken for whole: $(cat "$w/out")"; gone; exit 1; fi
grep -q '^STORE-MOVE-FAILED' "$w/out" || { echo "the failed move did not say so: $(cat "$w/out")"; gone; exit 1; }
[ -d "$w/old2/recordings" ] && [ ! -L "$w/old2/recordings" ] && [ "$(cat "$w/old2/recordings/a.mp3")" = "one recording" ] || { echo "the old recordings were touched after a copy that differed"; gone; exit 1; }
[ -d "$w/old2/music" ] && [ ! -L "$w/old2/music" ] || { echo "the old library was touched after a copy that differed"; gone; exit 1; }
gone
echo "storage-1: the pre-flight passed"
