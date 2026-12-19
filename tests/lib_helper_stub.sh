#!/bin/sh
# Stands in for pen_cmd.sh behind the fake hook in sharehttpd's tests: it
# files, lists and deletes a part the way lib_once.sh would, so that the
# server's music routes can be checked without the real helper's decoder.
#   HOOK_WORK   where the hook saved <verb>.in
#   MUSIC_DIR   the library's folder
set -u
W="${HOOK_WORK:?}"
LIB="${MUSIC_DIR:?}"
T="$LIB/library.tsv"
[ -f "$T" ] || : >"$T"
verb="$1"
body="$(cat "$W/$verb.in" 2>/dev/null)"
case "$verb" in
    lib-add)
        # The body is the part's name, or that and the file's name on the
        # phone after a tab (the server sends both since 2026-12-18): the
        # second is the title, as the real helper names a song with no tag.
        TAB="$(printf '\t')"
        name="${body%%"$TAB"*}"
        title=""
        [ "$body" != "$name" ] && title="${body#*"$TAB"}"
        [ -f "$LIB/incoming/$name.mp3" ] || { printf '{"ok":false,"error":"no_such_part"}\n'; exit 0; }
        n=$(wc -l <"$T" | tr -d ' ')
        [ -n "$title" ] || title="Song $n"
        id="m20261216T$(printf '%06d' $((200000 + n)))"
        while grep -q "^$id" "$T"; do n=$((n + 1)); id="m20261216T$(printf '%06d' $((200000 + n)))"; done
        mv -f "$LIB/incoming/$name.mp3" "$LIB/$id.mp3"
        printf '%s\t%s.mp3\t%s\tSinger\t3\t%s\t1\n' "$id" "$id" "$title" "$(wc -c <"$LIB/$id.mp3" | tr -d ' ')" >>"$T"
        printf '{"ok":true,"id":"%s","title":"%s","artist":"Singer","dur":3}\n' "$id" "$title"
        ;;
    lib-list)
        rows="" sep="" n=0 total=0
        while IFS=$(printf '\t') read -r id file title artist dur bytes added; do
            [ -n "$id" ] || continue
            n=$((n + 1))
            total=$((total + bytes))
            rows="$rows$sep{\"id\":\"$id\",\"title\":\"$title\",\"artist\":\"$artist\",\"dur\":$dur,\"bytes\":$bytes,\"n\":$n}"
            sep=","
        done <"$T"
        printf '{"ok":true,"count":%s,"free":498000000,"total_bytes":%s,"mode":"list","tracks":[%s]}\n' "$n" "$total" "$rows"
        ;;
    lib-delete)
        id="$body"
        if grep -q "^$id" "$T"; then
            grep -v "^$id" "$T" >"$T.tmp" && mv -f "$T.tmp" "$T"
            rm -f "$LIB/$id.mp3"
            printf '{"ok":true,"id":"%s"}\n' "$id"
        else
            printf '{"ok":false,"error":"no_such_track"}\n'
        fi
        ;;
    lib-state)
        printf '{"ok":true,"phase":"idle","id":"","pos":0,"total":0,"bitrate":0,"since":0,"err":""}\n'
        ;;
    *)
        printf '{"ok":false,"error":"bad_verb"}\n'
        ;;
esac
