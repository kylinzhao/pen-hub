#!/bin/sh
# to_store.sh <old root> <new root> — 录音 and 我的音乐 move from <old root> to
# <new root> (batch storage-1, 2026-12-17; docs/research/recorder.md section 2
# has the partitions and the owner's word). `recordings/` and `music/` are
# copied whole, dotfiles too; the sha256 of every file that was there is looked
# for under the new name; only then does the old folder go, and its name stays
# as a link to the new one, so that anything still naming the old path — a
# helper of an earlier batch put back by a rollback, a bridge on a computer
# that has not pulled — finds the files. A name that is a link already is left
# alone, so this runs again for nothing once it has run. What is under the new
# name and was not under the old (a recording made after the move) is left so.
#
# Answers 0 when both are under the new name; 1 when a copy could not be made
# or a file was not found there whole (and then nothing of the old was
# removed); 2 on a bad call. Nothing here starts or stops a recording, a song
# or the share server: the caller sees to it that none runs.
set -u

[ $# -eq 2 ] || { echo "usage: to_store.sh <old root> <new root>" >&2; exit 2; }
old=$1
new=$2
case "$new" in
    /*) ;;
    *) echo "to_store.sh: the new root is named by the links, so it is an absolute path" >&2; exit 2 ;;
esac
[ -n "$old" ] && [ "$old" != "$new" ] || { echo "to_store.sh: two different roots" >&2; exit 2; }
# Without comm a copy that differs would be taken for whole, as an empty answer.
command -v comm >/dev/null 2>&1 || { echo "STORE-MOVE-FAILED: no comm here to compare the copies"; exit 1; }

sums_of() {   # sums_of <folder>: the sha256 of every file below it, by its path there, sorted
    ( cd "$1" 2>/dev/null && find . -type f -exec sha256sum {} \; | LC_ALL=C sort )
}

t=/tmp/to-store.$$
rc=0
# The two folders under the new name, 755 whatever the umask: a batch is
# installed under adb's, which is 000. Nothing is copied when one cannot be made.
for name in recordings music; do
    mkdir -p "$new/$name" 2>/dev/null && chmod 755 "$new" "$new/$name" 2>/dev/null \
        || { echo "STORE-MOVE-FAILED: $new/$name cannot be made"; exit 1; }
done
for name in recordings music; do
    if [ -L "$old/$name" ]; then
        echo "already a link: $old/$name -> $(readlink "$old/$name")"
        continue
    fi
    [ -e "$old/$name" ] || { echo "not there to move: $old/$name"; continue; }
    [ -d "$old/$name" ] || { echo "STORE-MOVE-FAILED: $old/$name is not a folder"; rc=1; continue; }
    # Everything below, dotfiles too: a part of 语音速记's is one (.memo-*.part).
    if ! ( cd "$old/$name" && for f in * .[!.]* ..?*; do
               [ -e "$f" ] || [ -L "$f" ] || continue
               cp -a "$f" "$new/$name/" || exit 1
           done ); then
        echo "STORE-MOVE-FAILED: the copy of $name did not finish; nothing was removed"
        rc=1
        continue
    fi
    sync
    sums_of "$old/$name" >"$t.old"
    sums_of "$new/$name" >"$t.new"
    if [ -n "$(comm -23 "$t.old" "$t.new")" ]; then
        echo "STORE-MOVE-FAILED: these files of $name are not under the new name whole; nothing was removed"
        comm -23 "$t.old" "$t.new" | head -10
        rc=1
        continue
    fi
    if rm -rf "$old/$name" && ln -s "$new/$name" "$old/$name"; then
        echo "STORE-MOVED: $name -> $new/$name ($(wc -l <"$t.old" | tr -d ' ') files)"
    else
        echo "STORE-MOVE-FAILED: $name is copied, but its old folder could not be replaced"
        rc=1
    fi
done
rm -f "$t.old" "$t.new"
sync
exit $rc
