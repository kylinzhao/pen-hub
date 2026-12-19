#!/bin/sh
# lib_once.sh <verb> [argument] — 我的音乐 on the pen: the library and the
# player behind pen_cmd.sh, as docs/research/music.md tells it.
#
# A track is an MP3 with a line in <LIB_DIR>/library.tsv. At most one plays
# at a time, through lib_play.sh, which lib-play leaves behind and which is
# never this script's: so the sound goes on when the page that started it is
# gone. A request body, when the hook saved one, is in $WORK/<verb>.in; an
# argument on the command line comes first. Every answer is one line of JSON
# of at most 8 KB.
#
#   lib-list [first]   {"ok":true,"count","free","total_bytes","mode","tracks":[...]}
#                      the tracks in the order they were added, whatever the
#                      mode; twenty a page from place `first` (1 when absent)
#   lib-state          {"ok":true,"phase","id","pos","total","bitrate","since","err"}
#                      idle, playing, paused, stopped (silenced before its
#                      end: the place is kept), failed
#   lib-play <id> [pos]
#                      what played is stopped and this one starts, at frame
#                      `pos` or where it was last silenced; returns at once
#   lib-pause | lib-resume | lib-stop
#   lib-seek <+seconds | -seconds>
#   lib-step <+1 | -1>   the track before or after in the mode's order
#   lib-mode <list|one|shuffle>
#   lib-add <name>     files a whole part of <LIB_DIR>/incoming/ (api/upload's)
#   lib-delete <id>
#   lib-share-on | lib-share-off   the recorder's sharehttpd, started by the
#                      recorder's own rec-share-on, which gives the server
#                      this library's folder as MUSIC_DIR: the page it serves
#                      then carries the 音乐 tab, whose paths under music/
#                      come back to this helper through the hook (music.md
#                      section 5).
#
# A refusal is {"ok":false,"error":"<why>"}: bad_id, bad_verb, bad_mode,
# bad_seek, bad_step, no_such_track, not_playing, not_paused, playing,
# not_mp3, no_room, cannot_write, no_wifi, no_server.
#
# For the tests on a Mac the helper takes its tools from the environment:
# MPG (mpg123), APLAY, WORK for $W, LIB_DIR, SH for the shell lib_play.sh
# runs under, and PROC for /proc.
set -u

UNIFIED="${UNIFIED:-$(cd "$(dirname "$0")" && pwd)}"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
LIB_DIR="${LIB_DIR:-/mnt/sdcard/vibewand/music}"   # the pen's big partition, 2.9 GB, where the recordings live too
MPG="${MPG:-mpg123}"
APLAY="${APLAY:-aplay}"
DATE="${DATE:-date}"
DF="${DF:-df}"
FLOCK="${FLOCK:-flock}"
IPCMD="${IPCMD:-ip}"
SQLITE="${SQLITE:-sqlite3}"
SH="${SH:-/bin/sh}"
PROC="${PROC:-/proc}"
RECORDER="${RECORDER:-$UNIFIED/recorder_once.sh}"
PLAY="${PLAY:-$UNIFIED/lib_play.sh}"

LIST_MAX=20                   # a page of the list: the hook answers at most 8 KB
FREE_MIN=20480                # KB left under which nothing is added
ADD_MAX=33554432              # the largest file lib-add takes: 32 MB
IDPAT='m[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]'
PARTPAT='[a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9][a-z0-9]'
GOOD="^${IDPAT}"'\t[^\t]+\t[^\t]*\t[^\t]*\t[0-9]+\t[0-9]+\t[0-9]+$'
TAB='	'   # the field separator of a line of the table, for cutting one in the shell
INDEX="$LIB_DIR/library.tsv"
INCOMING="$LIB_DIR/incoming"
PREFS="$LIB_DIR/prefs.json"
STATE="$WORK/player-state.json"
PIDFILE="$WORK/player.pid"
DECFILE="$WORK/player-dec.pid"
PLAYFILE="$WORK/player-play.pid"
CTRL="$WORK/player.ctrl"      # pause / resume, read by lib_play.sh and removed

# ---- answering ----
ok() { printf '{"ok":true%s}\n' "${1:+,$1}"; exit 0; }
err() { printf '{"ok":false,"error":"%s"%s}\n' "$1" "${2:+,$2}"; exit 0; }
now() { "$DATE" +%s; }
size_of() { wc -c 2>/dev/null <"$1" | tr -d ' '; }
free_kb() {
    v=$("$DF" -k "$LIB_DIR" 2>/dev/null | awk 'NR == 2 { print $4 + 0 }')
    printf '%s' "${v:-0}"
}
free_bytes() {   # the same room in bytes: the unit lib-list's "free" is written in (the page divides by 1,048,576)
    printf '%s' "$(( $(free_kb) * 1024 ))"
}

# ---- the table ----
# The line is <id>\t<file>\t<title>\t<artist>\t<dur>\t<bytes>\t<added>, oldest
# first, and library.tsv is only ever replaced whole, under its lock.
filed() {   # how many tracks are filed and their bytes: "count bytes"
    awk -F'\t' -v good="$GOOD" '$0 ~ good { n++; b += $6 } END { print n + 0, b + 0 }' "$INDEX" 2>/dev/null
}
row_of() {   # <id>: the line of that track, empty when there is none
    [ -r "$INDEX" ] || return 0
    awk -F'\t' -v id="$1" -v good="$GOOD" '$0 ~ good && $1 == id' "$INDEX" | head -1
}
place_of() {   # <id>: its place in the table, 1-based, 0 when it has none
    awk -F'\t' -v id="$1" -v good="$GOOD" '$0 ~ good { n++; if ($1 == id) { print n; exit } } END { print 0 }' "$INDEX" 2>/dev/null | head -1
}
track_at() {   # <place>: the id at that place, empty when there is none
    awk -F'\t' -v p="$1" -v good="$GOOD" '$0 ~ good { n++; if (n == p) { print $1; exit } }' "$INDEX" 2>/dev/null | head -1
}
# What may reach a command line, an awk program or a SQL string: checked by
# deletion (tr -d keeps nothing but the allowed marks), never by a pattern
# range, which some locales fold case-insensitively.
only_marks() {   # only_marks <marks> <string>
    [ "$(printf '%s' "$2" | tr -d "$1")" = "" ]
}
check_id() {   # an id (m<date>T<time>) or a part's name
    [ -n "$1" ] && [ "${#1}" -le 23 ] && only_marks 'a-zA-Z0-9-' "$1"
}
check_part() {   # a part's name as api/upload writes it: eight lowercase letters or digits
    [ "${#1}" -eq 8 ] && only_marks 'a-z0-9' "$1"
}
# A name goes into JSON: a backslash and a quote are escaped, and a control
# character (a tab cannot be in a field, a newline cannot be in a line) is dropped.
json_escape() {
    printf '%s' "$1" | awk 'BEGIN { RS = "^$" } {
        out = ""
        n = length($0)
        for (i = 1; i <= n; i++) {
            c = substr($0, i, 1)
            if (c == "\\") { out = out "\\\\"; continue }
            if (c == "\"") { out = out "\\\""; continue }
            if (c < " " && c != "\t") continue
            out = out c
        }
        printf "%s", out }'
}
rows_json() {   # rows_json <first> <count>: those places of the table as a JSON array
    awk -F'\t' -v first="$1" -v count="$2" -v good="$GOOD" '
        function esc(s) {
            gsub(/\\/, "\\\\", s); gsub(/"/, "\\\"", s)
            gsub(/[\001-\037]/, "", s)
            return s
        }
        BEGIN { sep = "" }
        $0 ~ good {
            place++
            if (place < first) next
            if (place >= first + count) exit
            printf "%s{\"id\":\"%s\",\"title\":\"%s\",\"artist\":\"%s\",\"dur\":%s,\"bytes\":%s,\"n\":%d}",
                sep, $1, esc($3), esc($4), $5, $6, place
            sep = ","
        }' "$INDEX" 2>/dev/null
}

# ---- ID3 ----
# The text frames of the file's ID3v2 block (v2.3 and v2.4), as the pen has
# them: lame writes UTF-16 with a BOM for a Chinese title. sqlite3 turns the
# code points into UTF-8 (it has char() and cast(x'..' as text)); the pen has
# no iconv. Verified on the Mac on 2026-12-16 with a UTF-8, a UTF-16 and a
# Latin-1 tag under sh and dash, and on the pen with lame's own tag.
# hex_to_cp <hex> <le|be|bytes>: the code points of the hex, comma separated.
# The pen's awk (busybox) reads `out (expr)` as a call of a function out: the
# separator is kept in its own variable, which both awks take the same way.
# le/be read two bytes a unit (UTF-16), bytes reads one byte a code point
# (Latin-1). Units of a surrogate pair become one point. A zero unit ends.
hex_to_cp() {
    printf '%s' "$1" | awk -v how="$2" '
        function val(i, n) { v = 0; for (j = i; j < i + n; j++) { c = substr($0, j, 1); v = v * 16 + index("0123456789abcdef", tolower(c)) - 1 } return v }
        BEGIN { n = 0; out = ""; high = -1 }
        {
            len = length($0)
            if (how == "bytes") {
                for (i = 1; i + 1 <= len; i += 2) {
                    cp = val(i, 2)
                    if (cp == 0) break
                    sep = (n++ ? "," : "")
                    out = out sep cp
                }
            } else {
                for (i = 1; i + 3 <= len; i += 4) {
                    if (how == "be") { cp = val(i, 2) * 256 + val(i + 2, 2) } else { cp = val(i + 2, 2) * 256 + val(i, 2) }
                    if (cp == 0) break
                    if (cp >= 55296 && cp <= 56319) { high = cp; continue }
                    if (cp >= 56320 && cp <= 57343) { if (high < 0) continue; cp = 65536 + (high - 55296) * 1024 + (cp - 56320); high = -1 }
                    sep = (n++ ? "," : "")
                    out = out sep cp
                }
            }
        }
        END { print out }'
}

# id3_frame <file> <frame id>: prints "<enc> <hex of the text>" when found
id3_frame() {
    f="$1"; want="$2"
    [ -r "$f" ] || return 1
    # v2.3 and v2.4: the header's size is syncsafe; a frame's size is plain
    # big-endian in v2.3 and syncsafe in v2.4 (read from the version byte)
    hdr=$(head -c 10 "$f" | od -An -tx1 -v | tr -d ' \n')
    [ "${hdr#494433}" != "$hdr" ] || return 1
    ver=$(printf '%s' "$hdr" | cut -c7-8)
    # od on a Mac ends with an offset line (a bare 0) that busybox's omits:
    # only the first line is the number
    size=$(head -c 10 "$f" | od -An -tu1 -j6 -N4 | head -1 | awk '{ print $1 * 2097152 + $2 * 16384 + $3 * 128 + $4 }')
    case "$size" in ''|*[!0-9]*) return 1 ;; esac
    [ "$size" -gt 0 ] && [ "$size" -lt 4000000 ] || return 1
    off=10
    end=$((10 + size))
    while [ $((off + 10)) -le "$end" ]; do
        id=$(dd if="$f" bs=1 skip=$off count=4 2>/dev/null)
        case "$id" in T[A-Z0-9][A-Z0-9][A-Z0-9]) ;; *) break ;; esac
        l_raw=$(dd if="$f" bs=1 skip=$((off + 4)) count=4 2>/dev/null | od -An -tu1 | head -1 | tr -s ' ')
        len=$(printf '%s\n' "$l_raw" | awk '{ print $1 * 16777216 + $2 * 65536 + $3 * 256 + $4 }')
        if [ "$ver" = "04" ]; then
            len=$(printf '%s\n' "$l_raw" | awk '{ print $1 * 2097152 + $2 * 16384 + $3 * 128 + $4 }')
        fi
        case "$len" in ''|*[!0-9]*) break ;; esac
        [ "$len" -gt 0 ] && [ $((off + 10 + len)) -le "$end" ] || break
        if [ "$id" = "$want" ]; then
            enc=$(dd if="$f" bs=1 skip=$((off + 10)) count=1 2>/dev/null | od -An -tu1 | head -1 | awk '{ print $1 }')
            hex=$(dd if="$f" bs=1 skip=$((off + 11)) count=$len 2>/dev/null | od -An -tx1 -v | tr -d ' \n')
            printf '%s %s\n' "$enc" "$hex"
            return 0
        fi
        off=$((off + 10 + len))
    done
    return 1
}

# id3_text <file> <frame id>: the text in UTF-8, one line, or nothing
id3_text() {
    got=$(id3_frame "$1" "$2") || return 1
    enc=${got%% *}
    hex=${got#* }
    [ -n "$hex" ] || return 1
    case "$enc" in
        3) "$SQLITE" :memory: "select cast(x'$hex' as text);" 2>/dev/null ;;
        0) cps=$(hex_to_cp "$hex" bytes); [ -n "$cps" ] || return 1
           "$SQLITE" :memory: "select char($cps);" 2>/dev/null ;;
        1) # UTF-16 with a BOM: FF FE little-endian, FE FF big-endian
            bom=$(printf '%s' "$hex" | cut -c1-4 | tr 'A-F' 'a-f')
            body=$(printf '%s' "$hex" | cut -c5-)
            case "$bom" in
                fffe) cps=$(hex_to_cp "$body" le) ;;
                feff) cps=$(hex_to_cp "$body" be) ;;
                *) return 1 ;;
            esac
            [ -n "$cps" ] || return 1
            "$SQLITE" :memory: "select char($cps);" 2>/dev/null ;;
        2) cps=$(hex_to_cp "$hex" be); [ -n "$cps" ] || return 1
           "$SQLITE" :memory: "select char($cps);" 2>/dev/null ;;
        *) return 1 ;;
    esac
}

# ---- the state file, written whole ----
# {"phase","id","pos","total","bitrate","since","err"}: lib_play.sh writes it
# while a track sounds, this script when the phase changes by a verb.
state_get() {   # <key>: the state file's value, "" when there is none
    [ -r "$STATE" ] || return 0
    sed -n "s/.*\"$1\":\"\{0,1\}\([^\",}]*\)\"\{0,1\}.*/\1/p" "$STATE" | head -1
}
state_write() {   # <phase> <id> <pos> <total> <bitrate> <err>
    mkdir -p "$WORK" 2>/dev/null
    printf '{"ok":true,"phase":"%s","id":"%s","pos":%s,"total":%s,"bitrate":%s,"since":%s,"err":"%s"}\n' \
        "$1" "$2" "${3:-0}" "${4:-0}" "${5:-0}" "$(now)" "${6:-}" >"$STATE.tmp" 2>/dev/null \
        && mv -f "$STATE.tmp" "$STATE"
}
state_phase() {   # <phase> [err]: the state file with another phase, the rest as it was
    state_write "$1" "$(state_get id)" "$(state_get pos)" "$(state_get total)" "$(state_get bitrate)" "${2:-}"
}

# ---- preferences ----
# {"mode":"list","pos":{"<id>":<frames>,...}}: the mode, and where each track
# that was silenced before its end stopped. Replaced whole.
prefs_mode() {   # the saved mode, list when there is none or it is not one of the three
    m=""
    [ -r "$PREFS" ] && m=$(sed -n 's/.*"mode":"\([a-z]*\)".*/\1/p' "$PREFS" | head -1)
    case "$m" in one|shuffle) printf '%s' "$m" ;; *) printf 'list' ;; esac
}
prefs_pos() {   # <id>: the frame this track was last silenced at, 0 when none
    p=""
    [ -r "$PREFS" ] && p=$(sed -n "s/.*\"$1\":\([0-9][0-9]*\).*/\1/p" "$PREFS" | head -1)
    case "$p" in ''|*[!0-9]*) printf '0' ;; *) printf '%s' "$p" ;; esac
}
prefs_save() {   # prefs_save <mode> [id=frames ...]: rewrites prefs.json whole; a place not named is kept, a place of 0 is dropped
    pr_mode="$1"
    shift
    pr_out=""
    if [ -r "$PREFS" ]; then
        # the places saved so far, one id and one frame a line
        pr_old=$(sed -n 's/.*"pos":{\([^}]*\)}.*/\1/p' "$PREFS" | head -1 | tr -d '"' | tr ',' '\n' | tr ':' ' ')
        while read -r pr_id pr_frames; do
            [ -n "$pr_id" ] || continue
            check_id "$pr_id" || continue
            case "$pr_frames" in ''|*[!0-9]*) continue ;; esac
            pr_keep=1
            for pr_pair in "$@"; do
                if [ "${pr_pair%%=*}" = "$pr_id" ]; then pr_keep=0; fi
            done
            if [ "$pr_keep" = 1 ]; then pr_out="$pr_out\"$pr_id\":$pr_frames,"; fi
        done <<EOF
$pr_old
EOF
    fi
    for pr_pair in "$@"; do
        pr_id=${pr_pair%%=*}
        pr_frames=${pr_pair#*=}
        check_id "$pr_id" || continue
        case "$pr_frames" in ''|*[!0-9]*) continue ;; esac
        [ "$pr_frames" -gt 0 ] || continue
        pr_out="$pr_out\"$pr_id\":$pr_frames,"
    done
    mkdir -p "$LIB_DIR" 2>/dev/null
    printf '{"mode":"%s","pos":{%s}}\n' "$pr_mode" "${pr_out%,}" >"$PREFS.tmp" 2>/dev/null \
        && mv -f "$PREFS.tmp" "$PREFS"
}

# ---- processes ----
# A pid is the player's only while the process it names still says it is
# one: a number comes round again once its process is gone.
alive() { kill -0 "$1" 2>/dev/null; }
running() {   # <pid>: alive, and not a zombie waiting to be reaped
    kill -0 "$1" 2>/dev/null || return 1
    [ ! -d "$PROC" ] || [ "$(sed -n 's/.*) \([A-Z]\) .*/\1/p' "$PROC/$1/stat" 2>/dev/null)" != Z ]
}
cmdline() {   # <pid>: l_cmd is its command line, one line, empty when there is none
    # A process can end between the look and the read: that is no news.
    if [ -r "$PROC/$1/cmdline" ]; then
        l_cmd=$(tr '\0' ' ' <"$PROC/$1/cmdline" 2>/dev/null)
    else
        l_cmd=$(ps -o command= -p "$1" 2>/dev/null)
    fi
}
pid_is() {    # <pid> <pattern on the command line>
    cmdline "$1"
    [ -n "$l_cmd" ] || return 1
    printf '%s\n' "$l_cmd" | awk -v re="$2" '$0 ~ re { found = 1 } END { exit found ? 0 : 1 }'
}
role_pid() {   # <watch|dec|play>: l_out is that pid, empty when its file is gone, the process ended or the pid is somebody else's now
    case "$1" in
        # the pattern is on the whole command line: the program's name, then what it was given
        watch) l_f=player.pid;      l_re='lib_play[.]sh' ;;
        dec)   l_f=player-dec.pid;  l_re='(^|/)mpg123 .* -s ' ;;
        play)  l_f=player-play.pid; l_re='(^|/)aplay .* -t raw' ;;
        *) return 1 ;;
    esac
    l_out=""
    [ -r "$WORK/$l_f" ] || return 0
    read -r l_out <"$WORK/$l_f" || l_out=""
    case "$l_out" in ''|*[!0-9]*) l_out="" ;; esac
    [ -n "$l_out" ] || return 0
    pid_is "$l_out" "$l_re" || l_out=""
}
watching() { role_pid watch; [ -n "$l_out" ]; }

# ---- what a file is ----
# probe_file <file>: sets p_rate, p_ch, p_frames, p_dur, p_kbps from the
# file's first frame (about 30 ms), and returns 1 when it is not an MPEG
# audio stream mpg123 can read. $@ is not touched: the file stays $1, and
# every scratch name here is pf_, so nothing leaks into the caller's.
probe_file() {
    p_rate="" p_ch="" p_frames="" p_dur="" p_kbps=""
    [ -s "$1" ] || return 1
    pf_file=$1
    pf_head=$("$MPG" -t "$1" 2>&1 | grep '^MPEG ' | head -1)
    [ -n "$pf_head" ] || return 1
    # MPEG 1.0 L III cbr128 44100 j-s : the fifth word the bitrate, the
    # sixth the rate, the seventh the mode (mono, or a stereo kind)
    set -- $pf_head
    p_rate=${6:-}
    case "$7" in mono) p_ch=1 ;; *) p_ch=2 ;; esac
    p_kbps=$(printf '%s' "${5:-}" | tr -d 'a-zA-Z')
    set -- "$pf_file"
    case "$p_rate" in ''|*[!0-9]*) return 1 ;; esac
    case "$p_kbps" in ''|*[!0-9]*) p_kbps=0 ;; esac
    pf_first=$("$MPG" -v -n 1 "$1" 2>&1 >/dev/null | tr '\r' '\n' | grep '^> ' | head -1)
    # > 000+116  00:00.00+00:03.00 --- 100=100 128 kb/s : frames left, time left
    pf_left=${pf_first#*+}
    pf_left=${pf_left%% *}
    pf_min=$(printf '%s' "$pf_first" | sed -n 's/.*+\([0-9]*\):\([0-9]*\)\.\([0-9]*\) .*/\1/p' | head -1)
    pf_sec=$(printf '%s' "$pf_first" | sed -n 's/.*+\([0-9]*\):\([0-9]*\)\.\([0-9]*\) .*/\2/p' | head -1)
    case "$pf_min$pf_sec" in ''|*[!0-9]*) return 1 ;; esac
    p_dur=$(( ${pf_min:-0} * 60 + ${pf_sec:-0} ))
    case "$pf_left" in ''|*[!0-9]*) return 1 ;; esac
    p_frames=$pf_left
    return 0
}

# ---- the table, changed under its lock ----
# library.tsv is only ever replaced whole, through a temporary name and a
# rename, with the lock on library.lock held.
remove_line() (   # remove_line <id>: the table without that line; exit 2 when the line is not there
    "$FLOCK" -x 9 || exit 1
    awk -F'\t' -v id="$1" '$1 == id { found = 1 } END { exit !found }' "$INDEX" 2>/dev/null || exit 2
    awk -F'\t' -v id="$1" '$1 != id' "$INDEX" >"$INDEX.$$" \
        && mv -f "$INDEX.$$" "$INDEX" || { rm -f "$INDEX.$$"; exit 1; }
) 9>>"$LIB_DIR/library.lock"

# A whole .mp3 in the folder with no line (the pen died between the rename
# and the line, or a part arrived while the hook was down) gets one the next
# time the helper runs, from the file itself. Only a file named the way this
# helper names one, or a part api/upload named, is taken. **Nothing here
# removes a file but one that is not an MP3 at all**: a filing that fails for
# a reason that may pass (no room, a lock not got, a read-only disk) leaves
# the file where it is for the next time. A file is never a punishment.
adopt() {
    for f in "$LIB_DIR"/*.mp3 "$INCOMING"/*.mp3; do
        [ -e "$f" ] || continue
        base=${f##*/}
        base=${base%.mp3}
        printf '%s\n' "$base" | grep -Eq "^(${IDPAT}|${PARTPAT})$" || continue
        [ -n "$(row_of "$base")" ] && continue
        [ "$base" = "$(state_get id)" ] && continue
        # file_track tells a file that is not an MP3 (1) from one it could
        # not file now (2): the first goes, the second waits for the next time
        file_track "$f" "$base" >/dev/null 2>&1
        [ "$?" -ne 1 ] || rm -f "$f"
    done
    return 0
}

# file_track <file> <name>: gives the file its id and its line, and prints
# the id. Returns 1 when the file is not an MP3 (the caller may drop it), 2
# when it is one and could not be filed now (the caller leaves it alone).
# The line is written first, under the lock, and the file is renamed into
# the folder only once the line is there: so a failure leaves the file whole
# and where it was, and a line never names a file that is not.
file_track() {
    ft_file="$1"
    ft_name="$2"
    # The third argument is the name the file had on the phone, when the
    # server knows it (2026-12-18: a song with no tag was filed as cb0ym81i,
    # the part's name, which the owner read as "the song's name changed").
    ft_given="${3:-}"
    probe_file "$ft_file" || return 1
    ft_title=$(id3_text "$ft_file" TIT2 | head -1 | tr '\t\n' '  ' | sed 's/^ *//;s/ *$//')
    ft_artist=$(id3_text "$ft_file" TPE1 | head -1 | tr '\t\n' '  ' | sed 's/^ *//;s/ *$//')
    [ -n "$ft_title" ] || ft_title="$ft_name"
    if [ -z "$(id3_text "$ft_file" TIT2)" ] && [ -n "$ft_given" ]; then
        # the file's own name, without the extension, without marks a line cannot hold
        ft_title=$(printf '%s' "$ft_given" | tr '\t\n\r' '   ' | sed 's/ *$//; s/\.[Mm][Pp]3$//')
        [ -n "$ft_title" ] || ft_title="$ft_name"
    fi
    # a title is cut by characters, not bytes: a cut byte would end as a broken mark
    [ "${#ft_title}" -gt 120 ] && ft_title=$(printf '%s' "$ft_title" | cut -c1-120)
    [ "${#ft_artist}" -gt 120 ] && ft_artist=$(printf '%s' "$ft_artist" | cut -c1-120)
    ft_bytes=$(size_of "$ft_file")
    ft_added=$(now)
    # an id is a second, and is only used once
    ft_id="m$("$DATE" '+%Y%m%dT%H%M%S')"
    while [ -e "$LIB_DIR/$ft_id.mp3" ] || [ -n "$(row_of "$ft_id")" ]; do
        sleep 1
        ft_id="m$("$DATE" '+%Y%m%dT%H%M%S')"
    done
    mkdir -p "$LIB_DIR" 2>/dev/null
    [ -f "$INDEX" ] || : >>"$INDEX" 2>/dev/null || return 2
    # The file goes first, then the line, both under the lock: a reader that
    # finds the line finds the file. Should the line fail, the file is put
    # back where it was.
    if ! (
        "$FLOCK" -x 9 || exit 1
        [ -f "$INDEX" ] || exit 1
        mv -f "$ft_file" "$LIB_DIR/$ft_id.mp3" || exit 1
        if awk -F'\t' -v id="$ft_id" '$1 != id' "$INDEX" >"$INDEX.$$" 2>/dev/null \
            && printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$ft_id" "$ft_id.mp3" "$ft_title" "$ft_artist" "$p_dur" "$ft_bytes" "$ft_added" >>"$INDEX.$$" \
            && mv -f "$INDEX.$$" "$INDEX"; then
            exit 0
        fi
        rm -f "$INDEX.$$"
        mv -f "$LIB_DIR/$ft_id.mp3" "$ft_file"
        exit 1
    ) 9>>"$LIB_DIR/library.lock"; then
        return 2
    fi
    printf '%s\n' "$ft_id"
    return 0
}


# ---- stopping what plays ----
# Ends the decoder and the player by their pid files, each only while the pid
# still names our program, and waits until nothing of the chain runs.
chain_stop() {   # ends the watcher, the decoder and the player, each by its pid file and only while the pid still names our program
    w=""; d=""; p=""
    role_pid watch && w=$l_out
    role_pid dec && d=$l_out
    role_pid play && p=$l_out
    if [ -z "$w" ] && [ -z "$d" ] && [ -z "$p" ]; then
        rm -f "$PIDFILE" "$DECFILE" "$PLAYFILE" "$CTRL"
        return 0
    fi
    # The watcher first, so that it does not read aplay's end as the pen's
    # silence and keep a place for a track the child stopped.
    [ -z "$w" ] || kill -TERM "$w" 2>/dev/null
    # The player, then the decoder: with nobody to write to the decoder ends.
    [ -z "$p" ] || kill -TERM "$p" 2>/dev/null
    [ -z "$d" ] || kill -TERM "$d" 2>/dev/null
    i=0
    while [ "$i" -lt 40 ]; do
        still=0
        role_pid watch && still=1
        role_pid dec && still=1
        role_pid play && still=1
        [ "$still" = 1 ] || break
        sleep 0.05
        i=$((i + 1))
    done
    role_pid watch && kill -KILL "$l_out" 2>/dev/null
    role_pid dec && kill -KILL "$l_out" 2>/dev/null
    role_pid play && kill -KILL "$l_out" 2>/dev/null
    rm -f "$PIDFILE" "$DECFILE" "$PLAYFILE" "$CTRL"
    return 0
}

# ---- the body of a request ----
verb="${1:-lib-state}"
body="${2:-}"
if [ -z "$body" ] && [ -r "$WORK/$verb.in" ]; then
    # A body is one line. lib-add's holds a tab since 2026-12-18 (the part's
    # name and the file's name on the phone), so only the line's ends go.
    body=$(tr -d '\r' <"$WORK/$verb.in" | head -1)
fi

mkdir -p "$WORK" 2>/dev/null
case "$verb" in
    lib-list)
        adopt
        first=1
        case "$body" in '') ;; *[!0-9]*) first=1 ;; *) first=$body ;; esac
        [ "$first" -ge 1 ] || first=1
        set -- $(filed)
        ok "\"count\":${1:-0},\"free\":$(free_bytes),\"total_bytes\":${2:-0},\"mode\":\"$(prefs_mode)\",\"tracks\":[$(rows_json "$first" "$LIST_MAX")]"
        ;;
    lib-state)
        # the state file is the answer, as lib_play.sh writes it
        if [ -r "$STATE" ]; then
            cat "$STATE"
        else
            printf '{"ok":true,"phase":"idle","id":"","pos":0,"total":0,"bitrate":0,"since":0,"err":""}\n'
        fi
        ;;
    lib-play)
        check_id "$body" || err bad_id
        id=${body%% *}
        pos=${body#* }
        [ "$pos" = "$body" ] && pos=""
        row=$(row_of "$id")
        [ -n "$row" ] || err no_such_track
        # the same track already on is left alone
        if watching && [ "$(state_get phase)" = playing ] && [ "$(state_get id)" = "$id" ]; then
            ok "\"id\":\"$id\",\"changed\":false"
        fi
        chain_stop
        file=${row#*"$TAB"}; file=${file%%"$TAB"*}
        rate=""; ch=""
        probe_file "$LIB_DIR/$file" || err cannot_play "\"id\":\"$id\""
        rate=$p_rate; ch=$p_ch; total=$p_frames
        [ -n "$pos" ] || pos=$(prefs_pos "$id")
        case "$pos" in ''|*[!0-9]*) pos=0 ;; esac
        [ "$pos" -lt "$total" ] 2>/dev/null || pos=0
        # from the remembered place a track goes on; the place is forgotten once it is used
        prefs_save "$(prefs_mode)" "$id=0"
        state_write playing "$id" "$pos" "$total" 0 ""
        "$SH" "$PLAY" "$WORK" "$LIB_DIR/$file" "$id" "$rate" "$ch" "$pos" "$total" >/dev/null 2>&1 </dev/null &
        # up to two seconds for the chain to stand: a track that cannot start is said at once
        i=0
        while [ "$i" -lt 40 ]; do
            [ -r "$WORK/player.fail" ] && break
            watching && [ "$(state_get phase)" = playing ] && break
            sleep 0.05
            i=$((i + 1))
        done
        if [ -r "$WORK/player.fail" ]; then
            reason=$(cat "$WORK/player.fail")
            rm -f "$WORK/player.fail"
            err cannot_play "\"id\":\"$id\",\"why\":\"$reason\""
        fi
        watching || err cannot_play "\"id\":\"$id\""
        ok "\"id\":\"$id\",\"phase\":\"playing\",\"pos\":$pos"
        ;;
    lib-pause)
        watching || err not_playing
        phase=$(state_get phase)
        [ "$phase" = playing ] || err not_playing
        printf 'pause\n' >"$CTRL"
        ok "\"phase\":\"paused\""
        ;;
    lib-resume)
        watching || err not_paused
        [ "$(state_get phase)" = paused ] || err not_paused
        printf 'resume\n' >"$CTRL"
        ok "\"phase\":\"playing\""
        ;;
    lib-stop)
        if ! watching; then
            state_phase idle
            ok "\"phase\":\"idle\""
        fi
        id=$(state_get id)
        chain_stop
        state_write idle "$id" 0 0 0 ""
        prefs_save "$(prefs_mode)" "$id=0"
        ok "\"phase\":\"idle\""
        ;;
    lib-seek)
        watching || err not_playing
        [ "$(state_get phase)" = playing ] || [ "$(state_get phase)" = paused ] || err not_playing
        case "$body" in +[0-9]*|-[0-9]*) ;; *) err bad_seek ;; esac
        id=$(state_get id)
        row=$(row_of "$id")
        file=${row#*"$TAB"}; file=${file%%"$TAB"*}
        rate=$(state_get bitrate)
        probe_file "$LIB_DIR/$file" || err cannot_play "\"id\":\"$id\""
        pos=$(state_get pos)
        total=$p_frames
        was_paused=0
        [ "$(state_get phase)" = paused ] && was_paused=1
        # ten seconds of this file: the decoder counts frames, 38.28 a second at 44.1 kHz
        fps=$(( (p_rate + 578) / 1152 ))
        sign=${body%%"${body#?}"}
        secs=${body#?}
        if [ "$sign" = "-" ]; then
            new=$(( pos - fps * secs ))
        else
            new=$(( pos + fps * secs ))
        fi
        [ "$new" -ge 0 ] || new=0
        [ "$new" -lt "$total" ] || new=$(( total - 1 ))
        chain_stop
        state_write playing "$id" "$new" "$total" 0 ""
        "$SH" "$PLAY" "$WORK" "$LIB_DIR/$file" "$id" "$p_rate" "$p_ch" "$new" "$total" >/dev/null 2>&1 </dev/null &
        i=0
        while [ "$i" -lt 40 ]; do
            [ -r "$WORK/player.fail" ] && break
            watching && [ "$(state_get phase)" = playing ] && break
            sleep 0.05
            i=$((i + 1))
        done
        [ "$was_paused" = 1 ] && { sleep 0.3; printf 'pause\n' >"$CTRL"; }
        if [ -r "$WORK/player.fail" ]; then
            rm -f "$WORK/player.fail"
            err cannot_play "\"id\":\"$id\""
        fi
        ok "\"id\":\"$id\",\"pos\":$new"
        ;;
    lib-remember)
        # lib_play.sh calls this when aplay was ended by somebody else
        check_id "$2" || exit 0
        case "$3" in ''|*[!0-9]*) exit 0 ;; esac
        prefs_save "$(prefs_mode)" "$2=$3"
        exit 0
        ;;
    lib-step)
        case "$body" in +1|-1) ;; *) err bad_step ;; esac
        [ "$(filed | awk '{ print $1 }')" -ge 1 ] || err no_such_track
        id=$(state_get id)
        mode=$(prefs_mode)
        case "$mode:$body" in
            "one:") new=$id ;;
            "shuffle:")
                n=$(filed | awk '{ print $1 }')
                [ "$n" -gt 1 ] || new=$id
                if [ "$n" -gt 1 ]; then
                    # one byte of the pen's random, the place it points at; never this track
                    new=$id
                    while [ "$new" = "$id" ]; do
                        byte=$(od -An -tu1 -N1 /dev/urandom 2>/dev/null | head -1 | tr -d ' ')
                        case "$byte" in ''|*[!0-9]*) byte=0 ;; esac
                        new=$(track_at $(( byte % n + 1 )))
                    done
                fi
                ;;
            *)
                place=$(place_of "$id")
                [ "$place" -ge 1 ] || place=0
                new=$(track_at $(( place + body )))
                if [ -z "$new" ]; then
                    # the list goes round: past the last is the first, before the first the last
                    if [ "$body" = +1 ]; then new=$(track_at 1); else new=$(track_at "$(filed | awk '{ print $1 }')"); fi
                fi
                ;;
        esac
        [ -n "$new" ] || err no_such_track
        exec "$SH" "$0" lib-play "$new"
        ;;
    lib-mode)
        case "$body" in list|one|shuffle) ;; *) err bad_mode ;; esac
        prefs_save "$body"
        ok "\"mode\":\"$body\""
        ;;
    lib-add)
        # The body is the part's name, or that and the file's name on the
        # phone, separated by a tab (the server sends both since 2026-12-18).
        name="${body%%"$TAB"*}"
        given=""
        if [ "$body" != "$name" ]; then
            given="${body#*"$TAB"}"
            given=$(printf '%s' "$given" | tr -d '\n\r' | sed 's/^ *//;s/ *$//' | cut -c1-200)
        fi
        check_part "$name" || err bad_id
        [ -e "$INCOMING/$name.mp3" ] || err no_such_part
        [ "$(size_of "$INCOMING/$name.mp3")" -le "$ADD_MAX" ] || err too_large
        [ "$(free_kb)" -ge "$FREE_MIN" ] || err no_room
        id=$(file_track "$INCOMING/$name.mp3" "$name" "$given")
        rc=$?
        if [ "$rc" -eq 1 ]; then
            rm -f "$INCOMING/$name.mp3"
            err not_mp3
        fi
        if [ "$rc" -ne 0 ]; then err cannot_write; fi
        row=$(row_of "$id")
        title=$(printf '%s' "$row" | cut -f3)
        artist=$(printf '%s' "$row" | cut -f4)
        dur=$(printf '%s' "$row" | cut -f5)
        ok "\"id\":\"$id\",\"title\":\"$(json_escape "$title")\",\"artist\":\"$(json_escape "$artist")\",\"dur\":$dur"
        ;;
    lib-delete)
        check_id "$body" || err bad_id
        [ -n "$(row_of "$body")" ] || err no_such_track
        if watching && [ "$(state_get id)" = "$body" ]; then
            err playing "\"id\":\"$body\""
        fi
        row=$(row_of "$body")
        file=${row#*"$TAB"}; file=${file%%"$TAB"*}
        remove_line "$body"
        rc=$?
        if [ "$rc" -eq 2 ]; then err no_such_track; fi
        if [ "$rc" -ne 0 ]; then err cannot_write; fi
        rm -f "$LIB_DIR/$file"
        prefs_save "$(prefs_mode)" "$body=0"
        ok "\"id\":\"$body\""
        ;;
    lib-share-on | lib-share-off)
        # The recorder's server, with this library's folder when it has one. The
        # recorder's verbs are rec-share-on and rec-share-off: the prefix changes,
        # it is not only taken off (2026-12-18: `share-on` was passed, and the
        # recorder answered unknown_verb to a child's tap on 传歌).
        exec "$RECORDER" "rec-${verb#lib-}"
        ;;
    *)
        err bad_verb
        ;;
esac
