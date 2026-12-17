#!/bin/sh
# dict_once.sh <verb> — 听写 on the pen: the pen reads a word on a timer, the child
# writes the English on paper and marks every answer; the marks stay on the pen
# until the hub takes them. docs/research/dictation.md is the design: section 5
# for the verbs and the frame, 3 for the files, 9 for the sync. The answer is one
# line of JSON.
#
#   dict-sync                     starts a sync (section 9) and answers at once
#   dict-state                    what the last sync did, read from the state file
#   dict-sources                  the first page's list with its counts, and the preferences
#   dict-prefs                    the body {"mode","gap"} is remembered (prefs.json)
#   dict-open                     {"source","scope","mode","gap"}: picks the words, a new session.json
#   dict-resume                   {"sid"}, or nothing: the frame; a session in its reading comes back paused
#   dict-next                     {"sid","pos"}: the slot of word pos is over
#   dict-say                      {"sid","pos"}: in a Chinese round, the Chinese of word pos
#   dict-hint                     {"sid","pos"}: a hint on the word in place
#   dict-pause | dict-continue    {"sid"}: the timer's state, kept for a restart of the app
#   dict-end                      {"sid"}: reading → marking, the words not read leave the round
#   dict-mark                     {"sid","pos","ok"}: marks the word in place and moves on
#   dict-back                     {"sid","pos"}: one word back, its mark still changeable
#   dict-again                    {"sid"}: a new round of the words marked wrong
#   dict-leave                    {"sid"}: the run page was left
#   dict-close                    {"sid"}: the score page was left: session.json goes
#   cards-book                    {"id":"wb-…","at":0}: 单词自测卡, a word book's words with
#                                 their Chinese, fifty from at; next says where the next fifty
#                                 begin, or is null. Read only
#   sync                          the worker dict-sync starts; no page calls it
#
# The body of a call is in $WORK/<verb>.in, where the hook puts it, and it is
# taken once: the file is moved away before the verb reads it, so a request that
# comes with no body (the hook leaves the last file where it is) never repeats
# the one before. A verb that needs a body and finds it missing, not JSON, or
# without the fields it names (a mode that is not en or zh, a gap that is not
# 10, 15 or 20) answers {"ok":false,"error":"no_body","frame":…} and does
# nothing: an error carries the frame of the round in place, or null.
#
# Every verb on a round answers the frame, the whole of what the page may show:
# {"ok":true,"sid","phase","paused","round","pos","count","of","mode","gap",
#  "source","scope","text","zh","hinted","hint","right","wrong","hinted_n","stale"}.
#  source and scope name the round, so that a page that resumes it can title
#  itself. text and zh
# are cut to 120 characters and the Chinese of a word to 12, so it is under a
# kilobyte. A change asked of a word that is not the one in place, or at a moment
# it does not apply to (a late reply, a double tap) answers the frame with stale
# true, and nothing moves. The four verbs of the first page carry the frame of
# the round in place under "frame", or null.
#
# What is kept, under /userdata/vibewand/dictation/ (section 3):
#   CURRENT                  the generation in use; a reader takes it once per command
#   gen/<n>/words.tsv        the hub's looked-up words: text, last_seen, times, detail
#   gen/<n>/local.tsv        the pen's own last 30 lookups, same columns, from a copy of
#                            the stock database
#   gen/<n>/dict.tsv         what the factory dictionary said of a word, asked by its
#                            folded (lower-cased) text: text, headword, short (the short
#                            meaning), first (the first sense) and spelled (the spelling
#                            it was answered for); a word the dictionary does not know
#                            has no headword, and is never dictated
#   gen/<n>/books.tsv, gen/<n>/books/<id>.tsv   the index and each book
#   results.jsonl, results.cursor, results-bad.jsonl   the marks, how many lines the hub
#                            took, and the lines it refused
#   prefs.json, session.json, session.lock
#   sync.lock, sync-state.json   one sync at a time, and what the last one did
#
# The pen's sed, cut and awk count bytes, so every piece of text and JSON work is
# sqlite3. The tab-separated files are written by a select (their tabs are char(9)
# in it) and read back with .import in tabs mode, which needs the table made
# first; no field holds a tab, a line break or a leading quote, since the import
# has taken a leading quote differently from one SQLite to the next.
set -u

UNIFIED="${UNIFIED:-$(cd "$(dirname "$0")" && pwd)}"
WORK="${WORK:-/tmp/vibewand-pen-cmd}"
DICT_DIR="${DICT_DIR:-/userdata/vibewand/dictation}"
VW_DIR="${VW_DIR:-/userdata/vibewand}"
STOCK_DB="${STOCK_DB:-/userdata/databases/dictpen-DATA.db}"
FACTORY_DICT="${FACTORY_DICT:-/aidata/dictionary/dict.db}"
SQLITE3="${SQLITE3:-sqlite3}"
CURL="${CURL:-curl}"
FLOCK="${FLOCK:-flock}"
DATE="${DATE:-date}"
OD="${OD:-od}"
APLAY="${APLAY:-aplay}"
TTS_BIN="${TTS_BIN:-/userdata/vibewand/vibewandd}"
STOP_SPEECH="${STOP_SPEECH:-$UNIFIED/stop_speech.sh}"
CLOUD_ENV="${PEN_HUB_CLOUD_ENV:-$VW_DIR/cloud.env}"
VOICE_FILE="${PEN_VOICE_FILE:-$VW_DIR/voice.json}"
VOICES="${PEN_VOICES_FILE:-$UNIFIED/voices.json}"
PLAN_TTS_URL="${PLAN_TTS_URL:-https://openspeech.bytedance.com/api/v3/plan/tts/unidirectional}"
SPEAK_WORK="${PEN_SPEAK_WORK:-/tmp/vibewand-capture-once}"
URANDOM="${URANDOM:-/dev/urandom}"
SAY_GAP="${SAY_GAP:-1.5}"       # a second and a half after the sound ended
NOW="${NOW:-}"                  # the pen's wall clock, YYYY-MM-DD HH:MM:SS, for the tests; empty on the pen

SESSION="$DICT_DIR/session.json"
RESULTS="$DICT_DIR/results.jsonl"
CURSOR="$DICT_DIR/results.cursor"
STATE="$DICT_DIR/sync-state.json"
COUNTER="$WORK/dict-say.n"
LOCAL_MAX=30                    # the stock app keeps the last 30 lookups (n1-lookup-storage.md §3)
BATCH=50                        # marks to the hub in one request
ROUND_MAX=200                   # words in a round
TAB=$(printf '\t')

# A day is sqlite's own calendar's, since busybox date has no -d. NOW is already
# the pen's wall clock, so localtime is not put over it again: sqlite would read
# 23:59 of the pen as a time of another zone and name the day after.
case "$NOW" in
    [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]\ [0-9][0-9]:[0-9][0-9]:[0-9][0-9]) CLOCK="'$NOW'" ;;
    *) CLOCK="'now', 'localtime'" ;;
esac

answer() { printf '%s\n' "$1"; exit 0; }
# fail <error>: the error and the frame of the round in place, or null, so that a
# page is never left without what it may show
fail() { printf '{"ok":false,"error":"%s","frame":%s}\n' "$1" "$(frame_or_null)"; exit 0; }
no_body() { fail no_body; }

# jsql <sql...>: sqlite3 over an empty database. A query that cannot be made prints nothing.
jsql() { "$SQLITE3" :memory: "$@" 2>/dev/null; }

digits() { case "$1" in ''|*[!0-9]*) return 1 ;; esac; }

# tf <0|1>: JSON true or false
tf() { [ "$1" = 1 ] && printf 'true' || printf 'false'; }

# clean <expression>: a field as it goes into a tab-separated file: no tab, no
# line break, and no quote at its start. .import takes a leading quote, double
# or single, as the start of a quoted field and reads on to the end of the
# file: one meaning saved as "猫 made a book of 201 rows into one row (SQLite
# 3.21 and 3.53, 2026-12-17).
clean() {
    printf '%s' "ltrim(replace(replace(replace(trim($1), char(9), ' '), char(10), ' '), char(13), ' '), '\"''')"
}

# results_imports: results.jsonl as table raw(line), a physical line a row, so
# that a line's number n is its rowid minus 1, as the cursor counts them: every
# line counts, a blank one too, with or without a newline at the end (measured
# on SQLite 3.21 and 3.53). ISMARK says of a row whether it is a whole mark, a
# JSON object with a text id. Any other line, a torn one written as the pen
# died, is left alone by every count and is sent to no hub.
ISMARK="case when json_valid(raw.line) then json_type(raw.line) = 'object' and typeof(json_extract(raw.line, '\$.id')) = 'text' and json_extract(raw.line, '\$.id') <> '' else 0 end"
results_imports() {
    printf '.mode tabs\ncreate table raw(line);\n.import %s raw\n' "$(there "$DICT_DIR" results.jsonl)"
}

# LOOKED: the tables the pick and the counts share, so they cannot disagree. one is
# every looked-up word once, the hub's and the pen's: a word in both is one row with
# the later time, that row's spelling and its detail. wr is each word's latest mark,
# and top its place in results.jsonl (raw, a line a row: results_imports).
LOOKED="looked as (
    select 0 as src, lower(trim(coalesce(text, ''))) as k, coalesce(text, '') as text,
           replace(substr(coalesce(last_seen, ''), 1, 19), 'T', ' ') as seen, trim(coalesce(detail, '')) as detail
    from words
    union all
    select 1, lower(trim(coalesce(text, ''))), coalesce(text, ''),
           replace(substr(coalesce(last_seen, ''), 1, 19), 'T', ' '), trim(coalesce(detail, ''))
    from local),
one as (select k, text, seen, detail from (
    select k, text, seen, detail, max(seen || case src when 0 then '1' else '0' end) as top from looked group by k)),
marks as (select raw.rowid - 1 as n, json_extract(raw.line, '\$.text') as text, json_extract(raw.line, '\$.ok') as ok from raw where $ISMARK),
wr as (select k, text, ok, top from (
    select lower(coalesce(text, '')) as k, text, ok, max(n) as top from marks group by lower(coalesce(text, ''))))"

# BOOK_WORDS: a word book's words as candidates, by their folded text, with the parent's
# hint, the looked-up detail and what the dictionary said of that fold, in the book's
# order. MEANT: the Chinese of a candidate, by the rule the comment in do_open states.
# do_open picks a round of 听写 through both, and cards-book reads a word book through both.
BOOK_WORDS="cand_book as (
    select lower(trim(coalesce(b.text, ''))) as k, trim(coalesce(b.text, '')) as text, trim(coalesce(b.text, '')) as head,
           trim(coalesce(o.detail, '')) as detail, trim(coalesce(d.short, '')) as short, trim(coalesce(d.first, '')) as first,
           coalesce(b.hint, '') as hint, '' as seen, cast(b.rowid as integer) as ord
    from book b
    left join one o on o.k = lower(trim(coalesce(b.text, '')))
    left join dict d on d.text = lower(trim(coalesce(b.text, ''))))"
MEANT="c1 as (select *, substr(detail, 1, instr(detail || '；', '；') - 1) as sd,
              substr(short, 1, instr(short || '；', '；') - 1) as ss,
              substr(first, 1, instr(first || '；', '；') - 1) as sf from cand),
c2 as (select *, coalesce((select min(i) from p where unicode(substr(sd, i, 1)) > 127), 0) as kd,
                     coalesce((select min(i) from p where unicode(substr(ss, i, 1)) > 127), 0) as ks,
                     coalesce((select min(i) from p where unicode(substr(sf, i, 1)) > 127), 0) as kf from c1),
c3 as (select *,
    case when kd > 0 and not exists (select 1 from p where i < kd and not (unicode(substr(sd, i, 1)) between 97 and 122 or unicode(substr(sd, i, 1)) in (46, 32, 38, 47))) then substr(sd, kd) else sd end as bd,
    case when ks > 0 and not exists (select 1 from p where i < ks and not (unicode(substr(ss, i, 1)) between 97 and 122 or unicode(substr(ss, i, 1)) in (46, 32, 38, 47))) then substr(ss, ks) else ss end as bs,
    case when kf > 0 and not exists (select 1 from p where i < kf and not (unicode(substr(sf, i, 1)) between 97 and 122 or unicode(substr(sf, i, 1)) in (46, 32, 38, 47))) then substr(sf, kf) else sf end as bf
    from c2),
c4 as (select *, trim(substr(bd, 1, instr(bd || '，', '，') - 1)) as zd,
                     trim(substr(bs, 1, instr(bs || '，', '，') - 1)) as zs,
                     trim(substr(bf, 1, instr(bf || '，', '，') - 1)) as zf from c3),
c5 as (select *, coalesce(nullif(hint, ''), substr(nullif(zd, ''), 1, 12), substr(nullif(zs, ''), 1, 12), substr(nullif(zf, ''), 1, 12), '') as zh from c4)"

# load: the session in place as table s(j); a file that is not JSON reads as no session
load() {
    printf '%s' "create table s(j); insert into s select case when json_valid(t) then t else '{}' end from (select coalesce(cast(readfile('$SESSION') as text), '{}') as t);"
}

# facts: the session in place, one fact a line: sid phase paused round pos count of
# mode gap source scope, each behind a colon so that an empty one keeps its line.
# No session gives nothing.
facts() {
    jsql "$(load)" "select ':' || coalesce(json_extract(j, '\$.sid'), ''), ':' || coalesce(json_extract(j, '\$.phase'), ''), ':' || coalesce(json_extract(j, '\$.paused'), 0), ':' || coalesce(json_extract(j, '\$.round'), 0), ':' || coalesce(json_extract(j, '\$.pos'), 0), ':' || coalesce(json_array_length(j, '\$.words'), 0), ':' || coalesce(json_extract(j, '\$.of'), 0), ':' || coalesce(json_extract(j, '\$.mode'), ''), ':' || coalesce(json_extract(j, '\$.gap'), 0), ':' || coalesce(json_extract(j, '\$.source'), ''), ':' || coalesce(json_extract(j, '\$.scope'), '') from s" | tr '|' '\n'
}

# frame_sql <stale>: the frame of the session in table s. text is the word at pos as
# the dictionary spells it. A hint is the first letter and the letters' count in a
# Chinese round, and the Chinese in an English one.
frame_sql() {
    printf '%s' "with cur as (select value as v from json_each((select j from s), '\$.words') where key = json_extract((select j from s), '\$.pos')),
    word as (select max(coalesce(nullif(json_extract(v, '\$.head'), ''), json_extract(v, '\$.text'), '')) as t,
                    max(coalesce(json_extract(v, '\$.zh'), '')) as z,
                    max(coalesce(json_extract(v, '\$.hinted'), 0)) as h from cur),
    l(i, out) as (select 1, '' union all
                  select i + 1, out || case when i = 1 then substr((select t from word), 1, 1)
                                            when substr((select t from word), i, 1) = ' ' then ' '
                                            else ' _' end
                  from l where i <= min((select length(t) from word), 60))
select json_object(
    'ok', json('true'), 'sid', coalesce(json_extract(s.j, '\$.sid'), ''), 'phase', coalesce(json_extract(s.j, '\$.phase'), ''),
    'paused', json(case when json_extract(s.j, '\$.paused') then 'true' else 'false' end),
    'round', coalesce(json_extract(s.j, '\$.round'), 0), 'pos', coalesce(json_extract(s.j, '\$.pos'), 0),
    'count', coalesce(json_array_length(s.j, '\$.words'), 0), 'of', coalesce(json_extract(s.j, '\$.of'), 0),
    'mode', coalesce(json_extract(s.j, '\$.mode'), ''), 'gap', coalesce(json_extract(s.j, '\$.gap'), 0),
    'source', coalesce(json_extract(s.j, '\$.source'), ''), 'scope', coalesce(json_extract(s.j, '\$.scope'), ''),
    'text', coalesce(substr(t, 1, 120), ''), 'zh', coalesce(substr(z, 1, 120), ''),
    'hinted', json(case when h then 'true' else 'false' end),
    'hint', coalesce(case when h = 0 then ''
                 when json_extract(s.j, '\$.mode') = 'zh' then (select out || '（' || length(replace(t, ' ', '')) || ' 个字母）' from l where i = min(length(t), 60) + 1)
                 else z end, ''),
    'right', (select count(*) from json_each(s.j, '\$.words') where json_extract(value, '\$.ok') = 1),
    'wrong', (select count(*) from json_each(s.j, '\$.words') where json_extract(value, '\$.ok') = 0),
    'hinted_n', (select count(*) from json_each(s.j, '\$.words') where json_extract(value, '\$.hinted') = 1),
    'stale', json('$(tf "$1")'))
from s, word"
}

frame() {   # frame <stale>: the frame of the session in place
    out=$(jsql "$(load)" "$(frame_sql "$1")")
    [ -n "$out" ] || out='{"ok":false,"error":"no_frame"}'
    printf '%s\n' "$out"
}

stale_answer() { answer "$(frame 1)"; }

# frame_or_null: the frame of the round in place, or null
frame_or_null() {
    set -- $(facts)
    if [ "$#" -eq 11 ] && [ -n "${1#:}" ]; then frame 0; else printf 'null'; fi
}

# fields <path>...: the body's fields, one a line, each behind a colon so that an
# empty one keeps its line; nothing unless $IN is JSON and holds each of them as a
# text, a number or true or false
fields() {
    j="cast(readfile('$IN') as text)"
    where="json_valid($j)"
    cols=""
    for p in "$@"; do
        where="$where and json_type($j, '\$.$p') in ('text', 'integer', 'true', 'false')"
        cols="${cols:+$cols || char(10) || }':' || coalesce(json_extract($j, '\$.$p'), '')"
    done
    jsql "select $cols where $where"
}

# save <sql...>: the statements on the session in place. session.json is replaced
# whole, so a restart of the app finds the one before or the one after.
save() {
    "$SQLITE3" -bail :memory: "$(load)" "$@" "select j from s" >"$DICT_DIR/session.tmp" 2>/dev/null \
        && [ -s "$DICT_DIR/session.tmp" ] && mv -f "$DICT_DIR/session.tmp" "$SESSION" \
        || { rm -f "$DICT_DIR/session.tmp"; fail no_disk; }
}

# needs: the session in place. Its facts are left in sid phase paused round pos
# count of mode gap source scope.
needs() {
    set -- $(facts)
    [ "$#" -eq 11 ] && [ -n "${1#:}" ] || fail no_session
    sid=${1#:} phase=${2#:} paused=${3#:} round=${4#:} pos=${5#:} count=${6#:} of=${7#:} mode=${8#:}
    gap=${9#:}
    shift 9
    source=${1#:} scope=${2#:}
}

# asks <phase>... sid [<path>...]: a verb on a round. The body's fields are left in
# re and have to be whole; the session in place has to be the one the body names,
# and in one of the phases. So a stale body is no_body, whoever asks for it.
asks() {
    phases=" "
    while [ "$1" != sid ]; do phases="$phases$1 "; shift; done
    re=$(fields "$@")
    [ -n "$re" ] || no_body
    needs
    set -- $re
    [ "${1#:}" = "$sid" ] || stale_answer
    case "$phases" in *" $phase "*) ;; *) stale_answer ;; esac
}

# hush: whatever sounds is stopped, and the counter of dict-say moves: a reading
# that had not begun is not begun at all, and no second reading follows. The
# counter it leaves is in n.
hush() {
    sh "$STOP_SPEECH" >/dev/null 2>&1
    n=$(cat "$COUNTER" 2>/dev/null)
    digits "$n" || n=0
    n=$((n + 1))
    echo "$n" >"$COUNTER" 2>/dev/null
}

# G: the generation in use, read once for this command; empty before the first sync
G=""
g=$(cat "$DICT_DIR/CURRENT" 2>/dev/null)
if digits "$g" && [ -d "$DICT_DIR/gen/$g" ]; then G="$DICT_DIR/gen/$g"; fi

# there <dir> <name>: a tab-separated file for .import; one that is not there reads as no rows
there() { if [ -f "$1/$2" ]; then printf '%s' "$1/$2"; else printf /dev/null; fi; }

# .import reads tabs only in tabs mode, and tabs mode also quotes part of what it
# prints (the 3.53.4 of this Mac wraps a value with Chinese in it in double quotes),
# so a connection goes back to list mode before it prints anything.
#
# base_imports <dir>: words.tsv, local.tsv and dict.tsv under a generation, as tables
base_imports() {
    printf '.mode tabs
create table words(text, last_seen, times, detail);
.import %s words
create table local(text, last_seen, times, detail);
.import %s local
create table dict(text, headword, short, first, spelled);
.import %s dict
' "$(there "$1" words.tsv)" "$(there "$1" local.tsv)" "$(there "$1" dict.tsv)"
}

# book_imports <dir>: every book under <dir>/books as rows of one table,
# bookwords(bid, text, hint), its id beside its words. One table and not a union of selects:
# SQLite takes at most 500 terms in a compound select, and a union is a term a book.
book_imports() {
    printf 'create table bookwords(bid, text, hint);\n'
    for f in "$1"/books/*.tsv; do
        [ -f "$f" ] || continue
        bid=${f##*/}
        bid=${bid%.tsv}
        case "$bid" in
            wb-[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]) ;;
            *) continue ;;
        esac
        printf "create temp table one(text, hint);\n.import %s one\ninsert into bookwords select '%s', text, hint from one;\ndrop table one;\n" "$f" "$bid"
    done
}

# save_prefs <mode> <gap>: both choices, remembered from one round to the next
save_prefs() {
    printf '{"mode":"%s","gap":%s}\n' "$1" "$2" >"$DICT_DIR/prefs.tmp" 2>/dev/null \
        && mv -f "$DICT_DIR/prefs.tmp" "$DICT_DIR/prefs.json"
}

# ---- the round ----

do_open() {
    v=$(fields source scope mode gap)
    [ -n "$v" ] || no_body
    set -- $v
    src=${1#:} scope=${2#:} mode=${3#:} gap=${4#:}
    case "$mode" in en|zh) ;; *) no_body ;; esac
    case "$gap" in 10|15|20) ;; *) no_body ;; esac
    book=""
    # A round of 错词 or of a book names no scope.
    case "$src" in
        words) ;;
        wrong) scope="" ;;
        book:wb-[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]) book=${src#book:}; scope="" ;;
        *) fail no_words ;;
    esac
    # A scope with no word is no round: the page draws such a scope dim. 三天 and
    # 七天 count back from the day, the day included, and no further than it.
    case "$src:$scope" in
        words:today) where="substr(seen, 1, 10) = date($CLOCK)"; order="order by seen desc"; name=words ;;
        words:3d) where="substr(seen, 1, 10) between date($CLOCK, '-2 days') and date($CLOCK)"; order="order by seen desc"; name=words ;;
        words:7d) where="substr(seen, 1, 10) between date($CLOCK, '-6 days') and date($CLOCK)"; order="order by seen desc"; name=words ;;
        words:r50) where="1"; order="order by random()"; name=words ;;
        words:r100) where="1"; order="order by random()"; name=words ;;
        wrong:*) where="1"; order="order by ord"; name=wrong ;;
        book:*) where="1"; order="order by ord"; name=book ;;
        *) fail no_words ;;
    esac
    case "$scope" in r50) limit=50 ;; r100) limit=100 ;; *) limit=$ROUND_MAX ;; esac

    # Two rounds started in one second, or after the pen's clock moved, never
    # share an id: the start to the second, this pid, and four hexadecimal
    # characters of /dev/urandom.
    stamp=$("$DATE" '+%Y%m%dT%H%M%S')
    rand=$("$OD" -An -N2 -tx1 "$URANDOM" 2>/dev/null | tr -d ' \n')
    case "$rand" in [0-9a-f][0-9a-f][0-9a-f][0-9a-f]) ;; *) fail no_disk ;; esac
    sid="$stamp-$$-$rand"
    at=$("$DATE" '+%Y-%m-%dT%H:%M:%S')

    # Picking is one query over the files of the generation. A looked-up word is a
    # candidate when the factory dictionary knows its folded text, which dict.tsv
    # says with a headword; a fragment has none and is passed over in silence. A
    # word in both lists takes the later time. The Chinese is the first sense of
    # the word's newest detail, then the dictionary's short meaning, then its first
    # sense; the parent's meaning first for a word of a book. A sense is cut at
    # its first ； or ， and at 12 characters, without its part of speech (n., adj.,
    # v.&n.: lowercase letters, dots and & alone, so T恤 stays whole).
    bookfile=/dev/null
    if [ -n "$book" ] && [ -f "$G/books/$book.tsv" ]; then bookfile="$G/books/$book.tsv"; fi
    { base_imports "$G"
      results_imports
      printf 'create table book(text, hint);\n.import %s book\n' "$bookfile"
      printf '%s\n' ".mode list
with recursive
p(i) as (select 1 union all select i + 1 from p where i < 12),
$LOOKED,
cand_words as (
    select o.k as k, o.text as text, d.headword as head, o.detail as detail,
           trim(coalesce(d.short, '')) as short, trim(coalesce(d.first, '')) as first, '' as hint,
           o.seen as seen, 0 as ord
    from one o join dict d on d.text = o.k
    where d.headword <> ''),
cand_wrong as (
    select w.k as k, w.text as text, coalesce(nullif(d.headword, ''), w.text) as head,
           trim(coalesce(o.detail, '')) as detail, trim(coalesce(d.short, '')) as short, trim(coalesce(d.first, '')) as first,
           '' as hint, '' as seen, w.top as ord
    from wr w left join one o on o.k = w.k left join dict d on d.text = w.k
    where w.ok = 0),
$BOOK_WORDS,
cand as (select * from cand_$name where $where),
$MEANT,
picked as (select * from c5 $order limit $limit)
select json_object('sid', '$sid', 'source', '$src', 'scope', '$scope', 'mode', '$mode', 'gap', $gap, 'at', '$at',
    'phase', 'reading', 'paused', json('false'), 'round', 1, 'pos', 0, 'of', (select count(*) from picked),
    'words', (select json_group_array(json_object('text', text, 'head', head, 'zh', zh, 'hinted', json('false'), 'ok', null, 'read', json('false')))
              from picked))
"
    } | "$SQLITE3" -bail :memory: >"$DICT_DIR/session.tmp" 2>/dev/null || { rm -f "$DICT_DIR/session.tmp"; fail no_words; }
    picked_n=$(jsql "select count(*) from json_each(cast(readfile('$DICT_DIR/session.tmp') as text), '\$.words')")
    digits "$picked_n" && [ "$picked_n" -gt 0 ] || { rm -f "$DICT_DIR/session.tmp"; fail no_words; }
    mv -f "$DICT_DIR/session.tmp" "$SESSION" || { rm -f "$DICT_DIR/session.tmp"; fail no_disk; }
    save_prefs "$mode" "$gap"
    hush
    answer "$(frame 0)"
}

do_resume() {
    needs
    # A body is optional; one that names another round is late.
    if [ -s "$IN" ]; then
        v=$(fields sid)
        [ -z "$v" ] || { set -- $v; [ "${1#:}" = "$sid" ] || stale_answer; }
    fi
    [ "$phase" = reading ] && [ "$paused" = 0 ] && save "update s set j = json_set(j, '\$.paused', json('true'))"
    answer "$(frame 0)"
}

do_next() {
    asks reading sid pos
    set -- $re
    [ "${2#:}" = "$pos" ] || stale_answer
    [ "$paused" = 0 ] || stale_answer
    if [ "$pos" -lt $((count - 1)) ]; then
        save "update s set j = json_set(j, '\$.words[$pos].read', json('true'), '\$.pos', $((pos + 1)))"
    else
        # After the last slot the round goes on to the marking by itself.
        save "update s set j = json_set(j, '\$.words[$pos].read', json('true'), '\$.phase', 'marking', '\$.pos', 0)"
    fi
    [ "$mode" = zh ] && hush
    answer "$(frame 0)"
}

do_say() {
    asks reading sid pos
    set -- $re
    [ "${2#:}" = "$pos" ] || stale_answer
    [ "$paused" = 0 ] || stale_answer
    out=$(frame 0)
    # In an English round the page's own ttsManager speaks, and stop_speech.sh
    # would cut that too: nothing is touched.
    if [ "$mode" = zh ]; then
        zh=$(jsql "$(load)" "select coalesce((select json_extract(value, '\$.zh') from json_each((select j from s), '\$.words') where key = $pos), '')")
        hush
        if [ -n "$zh" ]; then ( trap '' HUP; say_worker "$n" "$zh" ) 9>&- >/dev/null 2>&1 </dev/null & fi
    fi
    answer "$out"
}

do_hint() {
    asks reading sid pos
    set -- $re
    [ "${2#:}" = "$pos" ] || stale_answer
    [ "$paused" = 0 ] || stale_answer
    save "update s set j = json_set(j, '\$.words[$pos].hinted', json('true'))"
    answer "$(frame 0)"
}

do_pause() {
    asks reading sid
    [ "$mode" = zh ] && hush
    save "update s set j = json_set(j, '\$.paused', json('true'))"
    answer "$(frame 0)"
}

do_continue() {
    asks reading sid
    save "update s set j = json_set(j, '\$.paused', json('false'))"
    answer "$(frame 0)"
}

do_end() {
    asks reading sid
    # A word is read when its slot began, so the one in place stays and the rest leave.
    save "update s set j = (select json_set(t.j, '\$.words', json((select json_group_array(json(value)) from json_each(t.j, '\$.words') where key <= $pos)), '\$.phase', 'marking', '\$.pos', 0, '\$.of', $((pos + 1)), '\$.paused', json('false')) from s t)"
    [ "$mode" = zh ] && hush
    answer "$(frame 0)"
}

# keep_marks: the marks of the round go to results.jsonl, one line a word. of is
# how many words the round held, so a round ended early is shown as what it was.
# A mark is written once: one whose id the file has already is not written again,
# so a round the pen left between this write and the session's update is not
# published twice, and an answer revised after that tells the hub no second
# thing. The file ends with a newline before anything is added, so that a line
# torn as the pen died takes no next line into itself.
keep_marks() {
    [ -f "$RESULTS" ] && [ -n "$(tail -c 1 "$RESULTS" 2>/dev/null)" ] && printf '\n' >>"$RESULTS" 2>/dev/null
    { printf '%s\n' "$(load)"
      printf '.mode tabs\ncreate table raw(line);\n.import %s raw\n.mode list\n' "$(there "$DICT_DIR" results.jsonl)"
      printf '%s\n' "with m as (select w.key as k, w.value as v,
        json_extract(s.j, '\$.sid') || '-' || json_extract(s.j, '\$.round') || '-' || (w.key + 1) as id from s, json_each(s.j, '\$.words') w)
select json_object('id', m.id,
        'at', coalesce(json_extract(m.v, '\$.at'), '$("$DATE" '+%Y-%m-%dT%H:%M:%S')'),
        'source', json_extract((select j from s), '\$.source'), 'scope', json_extract((select j from s), '\$.scope'),
        'mode', json_extract((select j from s), '\$.mode'), 'gap', json_extract((select j from s), '\$.gap'), 'round', json_extract((select j from s), '\$.round'), 'of', $count,
        'hint', json(case when json_extract(m.v, '\$.hinted') then 'true' else 'false' end),
        'text', coalesce(nullif(json_extract(m.v, '\$.head'), ''), json_extract(m.v, '\$.text'), ''),
        'ok', json(case when json_extract(m.v, '\$.ok') = 1 then 'true' else 'false' end))
        from m where json_extract(m.v, '\$.ok') is not null
          and not exists (select 1 from raw where case when json_valid(raw.line) then json_extract(raw.line, '\$.id') end = m.id)
        order by m.k"
    } | "$SQLITE3" -bail :memory: >>"$RESULTS" 2>/dev/null || fail no_disk
}

do_mark() {
    asks marking sid pos ok
    set -- $re
    ok=${3#:}
    [ "$ok" = 0 ] || [ "$ok" = 1 ] || no_body
    [ "${2#:}" = "$pos" ] || stale_answer
    at=$("$DATE" '+%Y-%m-%dT%H:%M:%S')
    save "update s set j = json_set(j, '\$.words[$pos].ok', $ok, '\$.words[$pos].at', '$at')"
    if [ "$pos" -lt $((count - 1)) ]; then
        save "update s set j = json_set(j, '\$.pos', $((pos + 1)))"
    else
        # The last one publishes the round.
        keep_marks
        save "update s set j = json_set(j, '\$.phase', 'done', '\$.pos', $count)"
    fi
    answer "$(frame 0)"
}

do_back() {
    asks marking sid pos
    set -- $re
    { [ "${2#:}" = "$pos" ] && [ "$pos" -gt 0 ]; } || stale_answer
    save "update s set j = json_set(j, '\$.pos', $((pos - 1)))"
    answer "$(frame 0)"
}

do_again() {
    asks done sid
    wrong_n=$(jsql "$(load)" "select count(*) from s, json_each(s.j, '\$.words') where json_extract(value, '\$.ok') = 0")
    digits "$wrong_n" && [ "$wrong_n" -gt 0 ] || stale_answer
    save "update s set j = (select json_set(t.j,
    '\$.words', json((select json_group_array(json_object('text', coalesce(json_extract(value, '\$.text'), ''), 'head', coalesce(json_extract(value, '\$.head'), ''), 'zh', coalesce(json_extract(value, '\$.zh'), ''), 'hinted', json('false'), 'ok', null, 'read', json('false')))
                      from json_each(t.j, '\$.words') where json_extract(value, '\$.ok') = 0 order by key)),
    '\$.round', json_extract(t.j, '\$.round') + 1, '\$.phase', 'reading', '\$.paused', json('false'), '\$.pos', 0,
    '\$.of', (select count(*) from json_each(t.j, '\$.words') where json_extract(value, '\$.ok') = 0)) from s t)"
    answer "$(frame 0)"
}

do_leave() {
    asks reading marking done sid
    if [ "$phase" = marking ]; then
        # The round ends with the words marked so far; the rest are dropped.
        keep_marks
        save "update s set j = (select json_set(t.j, '\$.words', json((select json_group_array(json(value)) from json_each(t.j, '\$.words') where json_extract(value, '\$.ok') is not null)), '\$.phase', 'done', '\$.pos', (select count(*) from json_each(t.j, '\$.words') where json_extract(value, '\$.ok') is not null)) from s t)"
    elif [ "$phase" = reading ]; then
        save "update s set j = json_set(j, '\$.paused', json('true'))"
    fi
    [ "$mode" = zh ] && hush
    answer "$(frame 0)"
}

do_close() {
    # The score page's way out alone: a round heard again keeps the sid, and a
    # close that comes late after 错的再听一遍 must not take that round.
    asks done sid
    out=$(frame 0)
    hush
    rm -f "$SESSION"
    answer "$out"
}

# ---- 单词自测卡

CARDS_PAGE=50                    # words in one answer: the hook answers 8 KB at most

# do_cards: the words of one word book with the Chinese a round of 听写 reads for it
# (the rule in do_open), fifty from `at` in the book's order, under the session's lock as
# every reader of a generation is. Nothing is written: no session, no mark, no preference.
# A book the pen does not have is no_book.
do_cards() {
    v=$(fields id)
    [ -n "$v" ] || no_body
    id=${v#:}
    case "$id" in wb-[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]) ;; *) fail no_book ;; esac
    at=$(fields at)
    at=${at#:}
    case "$at" in '') at=0 ;; esac
    digits "$at" || no_body
    [ -f "$G/books/$id.tsv" ] || fail no_book
    { base_imports "$G"
      printf 'create table book(text, hint);\n.import %s book\n' "$G/books/$id.tsv"
      printf '.mode tabs\ncreate table books(id, name, updated, count);\n.import %s books\n.mode list\n' "$(there "$G" books.tsv)"
      printf '%s\n' "with recursive
p(i) as (select 1 union all select i + 1 from p where i < 12),
$LOOKED,
$BOOK_WORDS,
cand as (select * from cand_book),
$MEANT
select json_object('ok', json('true'), 'id', '$id',
    'name', (select coalesce(max(name), '') from books where id = '$id'),
    'count', (select count(*) from c5),
    'next', case when (select count(*) from c5) > $at + $CARDS_PAGE then $at + $CARDS_PAGE else null end,
    'words', (select json_group_array(json_object('text', coalesce(nullif(head, ''), text, ''), 'zh', coalesce(zh, '')))
              from (select * from c5 order by ord limit $CARDS_PAGE offset $at)))
"
    } | "$SQLITE3" -bail :memory: 2>/dev/null | {
        IFS= read -r out
        [ -n "$out" ] || out='{"ok":false,"error":"no_book"}'
        printf '%s\n' "$out"
    }
}

# ---- the first page ----

do_prefs() {
    v=$(fields mode gap)
    [ -n "$v" ] || no_body
    set -- $v
    mode=${1#:} gap=${2#:}
    case "$mode" in en|zh) ;; *) no_body ;; esac
    case "$gap" in 10|15|20) ;; *) no_body ;; esac
    save_prefs "$mode" "$gap" || fail no_disk
    answer "{\"ok\":true,\"mode\":\"$mode\",\"gap\":$gap,\"frame\":$(frame_or_null)}"
}

# running: 1 while a sync holds its lock, else 0
running() {
    if ( "$FLOCK" -n 9 ) 9>>"$DICT_DIR/sync.lock" 2>/dev/null; then printf 0; else printf 1; fi
}

do_sources() {
    run=$(running)
    dir=${G:-$DICT_DIR}   # before the first sync every file reads as no rows
    # The counts of 生词本 are over the hub's list and the pen's own lookups
    # together, so they are right with the hub away. 错词 is counted on the pen
    # from its own results.
    { base_imports "$dir"
      book_imports "$dir"
      results_imports
      printf '%s\n' "$(load)"
      printf '.mode tabs
create table books(id, name, updated, count);
.import %s books
.mode list
' "$(there "$dir" books.tsv)"
      printf '%s\n' "with
$LOOKED,
known as (select o.k as k, o.seen as seen from one o join dict d on d.text = o.k where d.headword <> ''),
tot as (select count(*) as n from known),
bw as (select bid, text from bookwords)
select json_object(
    'ok', json('true'),
    'mode', (select case when json_valid(t) then coalesce(nullif(json_extract(t, '\$.mode'), ''), 'en') else 'en' end
             from (select cast(readfile('$DICT_DIR/prefs.json') as text) as t)),
    'gap', coalesce((select case when json_valid(t) then json_extract(t, '\$.gap') else 10 end
             from (select cast(readfile('$DICT_DIR/prefs.json') as text) as t)), 10),
    'sync', (select case when json_valid(t) then coalesce(json_extract(t, '\$.sync'), 'never') else 'never' end
             from (select cast(readfile('$STATE') as text) as t)),
    'running', json('$(tf "$run")'),
    'words', json_object(
        'today', (select count(*) from known where substr(seen, 1, 10) = date($CLOCK)),
        '3d', (select count(*) from known where substr(seen, 1, 10) between date($CLOCK, '-2 days') and date($CLOCK)),
        '7d', (select count(*) from known where substr(seen, 1, 10) between date($CLOCK, '-6 days') and date($CLOCK)),
        'r50', min(50, (select n from tot)), 'r100', min(100, (select n from tot)), 'all', (select n from tot)),
    'wrong', (select count(*) from wr where ok = 0),
    'books', (select json_group_array(json_object('id', b.id, 'name', b.name, 'updated', b.updated, 'count', cast(b.count as integer),
                 'wrong', (select count(*) from bw x join wr on wr.k = lower(coalesce(x.text, '')) where wr.ok = 0 and x.bid = b.id)))
              from books b order by b.rowid),
    'frame', (select case when json_extract(s.j, '\$.sid') is null then null else json(($(frame_sql 0))) end from s))
"
    } | "$SQLITE3" -bail :memory: 2>/dev/null | {
        IFS= read -r out
        [ -n "$out" ] || out='{"ok":false,"error":"no_disk"}'
        printf '%s\n' "$out"
    }
}

# field <name> <default>: a field of the state file as JSON has it, or the default
field() {
    printf "(select case when json_valid(t) then coalesce(json_extract(t, '\$.%s'), %s) else %s end from (select cast(readfile('%s') as text) as t))" \
        "$1" "$2" "$2" "$STATE"
}

do_state() {
    out=$(jsql "$(load)" "select json_object('ok', json('true'),
        'sync', $(field sync "'never'"), 'at', $(field at "''"), 'last', $(field last "''"),
        'step', $(field step 0), 'sent', $(field sent 0), 'words', $(field words 0), 'books', $(field books 0), 'bad', $(field bad 0),
        'running', json('$(tf "$(running)")'),
        'frame', (select case when json_extract(s.j, '\$.sid') is null then null else json(($(frame_sql 0))) end from s))")
    [ -n "$out" ] || out='{"ok":false,"error":"no_state"}'
    printf '%s\n' "$out"
}

# ---- dict-say in detail ----

still() { [ "$(cat "$COUNTER" 2>/dev/null)" = "$n" ]; }

plan_shape() {
    printf '%s' "$1" | grep -Eq '^zh_(female|male)_[a-z0-9]+_uranus_bigtts$'
}

# plan_says <text>: the plan's voice, with the request speak_once.sh makes, played
# by aplay as it arrives; true when the plan sent sound. A plan that says nothing
# for three seconds is given up (--speed-limit 1 --speed-time 3), and all at 12.
plan_says() {
    rm -f "$PCM"
    esc=$(printf '%s' "$1" | sed "s/'/''/g")
    "$SQLITE3" :memory: "select json_object('req_params', json_object('text', '$esc', 'speaker', '$speaker', 'audio_params', json_object('format', 'pcm', 'sample_rate', 16000, 'channel', 1, 'bits', 16)))" >"$REQ" 2>/dev/null || return 1
    # Asked again here, the last moment before the sound: the counter may have
    # moved while the request was made, and a word of the slot before must not
    # begin in the slot after it, nor after a 暂停.
    still || return 1
    "$CURL" -4 -sN --connect-timeout 2 --speed-limit 1 --speed-time 3 -m 12 -X POST "$PLAN_TTS_URL" \
        -H "X-Api-Key: $ARK_PLAN_API_KEY" -H "X-Api-Resource-Id: seed-tts-2.0" -H "Content-Type: application/json" \
        --data-binary @"$REQ" 2>/dev/null </dev/null \
        | sed -n 's/.*"data":"\([^"]*\)".*/\1/p' \
        | tr -d '\n' \
        | base64 -d \
        | tee "$PCM" \
        | "$APLAY" -q -D default -t raw -f S16_LE -r 16000 -c 1 >/dev/null 2>&1
    [ -s "$PCM" ]
}

# say_once: one reading, and none when the counter has moved first
say_once() {
    still || return 0
    if [ -n "$ARK_PLAN_API_KEY" ] && plan_says "$text"; then return 0; fi
    still || return 0
    [ -x "$TTS_BIN" ] && "$TTS_BIN" --tts-test "$text" >/dev/null 2>&1 </dev/null
    return 0
}

# say_worker <n> <text>: detached, for the counter's value n. The text once; then,
# a second and a half after the sound ended, once more, unless the counter moved
# (a newer 再读, the next word, a pause or the page left). When the plan gives no
# sound the pen's own voice says it, once.
say_worker() {
    n="$1"
    text="$2"
    PCM="$SPEAK_WORK/dict-say.$$.pcm"
    REQ="$SPEAK_WORK/dict-say.$$.json"
    mkdir -p "$SPEAK_WORK" 2>/dev/null
    trap 'rm -f "$PCM" "$REQ"' EXIT
    ARK_PLAN_API_KEY=""
    [ -r "$CLOUD_ENV" ] && . "$CLOUD_ENV"
    # The voice speak_once.sh picks, read the same way: the one chosen on the 音色
    # page while it has the plan's shape, else the one voices.json names, else the
    # voice the pen had before there was a page to choose on.
    chosen="${SPEAK_VOICE:-}"
    [ -n "$chosen" ] || chosen="$(sed -n 's/.*"speaker"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$VOICE_FILE" 2>/dev/null | head -1)"
    plan_shape "$chosen" || chosen="$(sed -n 's/.*"default":[[:space:]]*"\([^"]*\)".*/\1/p' "$VOICES" 2>/dev/null | head -1)"
    if plan_shape "$chosen"; then speaker="$chosen"; else speaker="zh_female_gaolengyujie_uranus_bigtts"; fi
    say_once
    sleep "$SAY_GAP"
    still && say_once
    return 0
}

# ---- the sync (section 9) ----

cfg() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "$VW_DIR/config.json" 2>/dev/null | head -1; }

home() {   # whether the home hub answers
    [ -n "$URL" ] && [ -n "$TOKEN" ] \
        && [ "$("$CURL" -4 -s --connect-timeout 2 -m 3 -o /dev/null -w '%{http_code}' "$URL/healthz" 2>/dev/null </dev/null)" = "200" ]
}

# get <route> <file>: 0 the hub answered 200 into the file, 1 a 404 (not yet), 2 anything else
get() {
    code=$("$CURL" -4 -s --connect-timeout 2 -m 30 -o "$2" -w '%{http_code}' \
        -H "Authorization: Bearer $TOKEN" "$URL$1" 2>/dev/null </dev/null)
    case "$code" in 200) return 0 ;; 404) return 1 ;; *) return 2 ;; esac
}

# state <done|away> <step> <generation>: what this sync did, where the page reads
# it and in the dictation directory. step is the last one that ran; last is the
# time of the last sync that was done; the words and books are the generation's in use.
state() {
    at=$("$DATE" '+%Y-%m-%dT%H:%M:%S')
    st="cast(readfile('$STATE') as text)"
    last=$(jsql "select case when json_valid(t) then case when json_extract(t, '\$.sync') = 'done' then coalesce(json_extract(t, '\$.at'), '') else coalesce(json_extract(t, '\$.last'), '') end else '' end from (select $st as t)")
    [ "$1" = done ] && last="$at"
    words=$(wc -l <"$3/words.tsv" 2>/dev/null | tr -d ' ')
    books=$(wc -l <"$3/books.tsv" 2>/dev/null | tr -d ' ')
    digits "$words" || words=0
    digits "$books" || books=0
    printf '{"sync":"%s","at":"%s","last":"%s","step":%s,"sent":%s,"words":%s,"books":%s,"bad":%s}\n' \
        "$1" "$at" "$last" "$2" "$sent" "$words" "$books" "$bad" >"$DICT_DIR/sync-state.tmp" 2>/dev/null \
        && mv -f "$DICT_DIR/sync-state.tmp" "$STATE"
    cp -f "$STATE" "$WORK/dictation.json" 2>/dev/null
}

# stopped <step>: the step after <step> failed. What was taken is kept, CURRENT
# stays where it was, and the old generation serves.
stopped() {
    rm -rf "$N" 2>/dev/null
    state away "$1" "$O"
    exit 0
}

# carry <file> <place>: a file of the old generation in the new one, by a hard link
# where the filesystem has them and by a copy otherwise. What is carried is never
# written into again: a newer one takes its place by rename, so the old generation,
# and a reader in it, are never touched.
carry() { ln "$1" "$2" 2>/dev/null || cp -f "$1" "$2" 2>/dev/null; }

# use_generation: the new generation is the one in use. That one rename is the
# moment. Two generations stay, the one in use and the one before it, which a
# reader that took CURRENT a moment ago is still reading; the rest go.
# Under the session's lock, which every reader holds while it imports the files
# of the generation it took: so a reader never loses its generation to this.
use_generation() (
    "$FLOCK" -x 9 || return 1
    echo "$new" >"$DICT_DIR/CURRENT.tmp" 2>/dev/null && mv -f "$DICT_DIR/CURRENT.tmp" "$DICT_DIR/CURRENT" 2>/dev/null || return 1
    for d in "$DICT_DIR"/gen/*; do
        m=${d##*/}
        if digits "$m" && [ "$m" -lt "$old" ]; then rm -rf "$d" 2>/dev/null; fi
    done
) 9>>"$DICT_DIR/session.lock"

# ask_dict: every text of the new generation that dict.tsv has not answered yet is
# asked of the factory dictionary in one scan, once a sync; with nothing new there
# is no scan, and the dictionary is not even opened. Measured on the pen with the
# stock app running (2026-12-16, 22:35): the scan takes 1 s for 500 words. It
# reads the index on text alone; the content of the rows it finds is read after
# that, by rowid. Of the heads that fold alike, the one shown is the word's own
# spelling, else the one in lower case, else the first: monday is Monday, and
# polish stays polish beside Polish. spelled is the spelling a fold was answered
# for: the newest the pen has seen of it, in the hub's list or its own.
# A fold is answered again when its newest spelling is not the one it was
# answered for and the dictionary has that spelling for a head of its own:
# polish was dictated, Polish was scanned, and from this sync the word is
# Polish, 波兰的 (2026-12-17). That is one indexed lookup a word, and no scan.
ask_dict() {
    ask="$WORK/dict-ask.$$"
    spell="$WORK/dict-spell.$$"
    # What is new: a fold dict.tsv has not, with the spelling it was seen with last.
    { base_imports "$N"
      book_imports "$N"
      results_imports
      printf '%s\n' ".mode list
create table asked(f, s);
with $LOOKED
insert into asked
    select distinct t.f, coalesce((select o.text from one o where o.k = t.f), t.s) from (
        select lower(trim(coalesce(text, ''))) as f, trim(coalesce(text, '')) as s from words
        union select lower(trim(coalesce(text, ''))), trim(coalesce(text, '')) from local
        union select lower(trim(coalesce(text, ''))), trim(coalesce(text, '')) from bookwords) t
    where t.f <> '' and t.f not in (select text from dict);
select f || char(9) || s from asked order by f, s;"
    } | "$SQLITE3" -bail :memory: >"$ask" 2>/dev/null || { rm -f "$ask"; return 1; }
    # What is seen under a new spelling: answered for one, seen last as another.
    { base_imports "$N"
      book_imports "$N"
      results_imports
      printf '%s\n' ".mode list
with $LOOKED
select o.k || char(9) || o.text from one o join dict d on d.text = o.k where d.spelled is not o.text order by o.k;"
    } | "$SQLITE3" -bail :memory: >"$spell" 2>/dev/null || { rm -f "$ask" "$spell"; return 1; }
    if [ ! -s "$ask" ] && [ ! -s "$spell" ]; then
        rm -f "$ask" "$spell"
        return 0
    fi
    short=$(clean "coalesce(json_extract(d.content, '\$[0].first_interpretation'), '')")
    first=$(clean "coalesce((select v.value from json_each(d.content, '\$[0].usual') u, json_each(u.value, '\$.values') v where typeof(v.value) = 'text' and trim(v.value) <> '' order by u.key, v.key limit 1), '')")
    if [ -s "$spell" ]; then
        # The folds whose newest spelling is a head of its own: that row replaces
        # the one answered before. The file is written whole, and not appended
        # to: one fold is one line.
        "$SQLITE3" -bail "file:$FACTORY_DICT?mode=ro" >"$N/dict.new" 2>/dev/null <<SQL || { rm -f "$ask" "$spell" "$N/dict.new"; return 1; }
.mode tabs
create temp table old(text, headword, short, first, spelled);
.import $N/dict.tsv old
create index old_t on old(text);
create temp table spell(f, s);
.import $spell spell
create index spell_f on spell(f);
create temp table again as
    select distinct sp.f as f, sp.s as s, d.rowid as id, d.text as headword
    from spell sp join en_zh_dict d on d.text = sp.s;
.mode list
select text || char(9) || headword || char(9) || short || char(9) || first || char(9) || coalesce(spelled, '')
from old where text not in (select f from again);
select a.f || char(9) || $(clean "a.headword") || char(9) || $short || char(9) || $first || char(9) || a.s
from again a join en_zh_dict d on d.rowid = a.id
order by a.f;
SQL
        mv -f "$N/dict.new" "$N/dict.tsv" || return 1
    fi
    rm -f "$spell"
    [ -s "$ask" ] || { rm -f "$ask"; return 0; }
    "$SQLITE3" -bail "file:$FACTORY_DICT?mode=ro" >>"$N/dict.tsv" 2>/dev/null <<SQL || { rm -f "$ask"; return 1; }
.mode tabs
create temp table asked(f, s);
.import $ask asked
create index asked_f on asked(f);
create temp table hit as
    select a.f as f, a.s as s, d.rowid as id, d.text as headword
    from en_zh_dict d cross join asked a
    where lower(d.text) = a.f;
.mode list
select a.f || char(9) || $(clean "coalesce(b.headword, '')") || char(9) || $short || char(9) || $first || char(9) || a.s
from asked a
left join (select f, id, headword from (
              select f, id, headword, min(rank || printf('%010d', id)) as best from (
                  select f, id, headword,
                         min(case when headword = s then 0 when headword = f then 1 else 2 end) as rank
                  from hit group by f, id, headword)
              group by f)) b on b.f = a.f
left join en_zh_dict d on d.rowid = b.id
order by a.f;
SQL
    rm -f "$ask"
}

sync_all() {
    # Whatever way the worker ends, its files in the pen's RAM go with it.
    trap 'rm -f "$WORK"/dict-*."$$" "$WORK/dict-db.copy" "$WORK/dict-db.copy-journal"' EXIT
    URL=$(cfg api_url)
    URL=${URL%/}
    TOKEN=$(cfg api_token)
    sent=0
    bad=0
    old=$(cat "$DICT_DIR/CURRENT" 2>/dev/null)
    digits "$old" || old=0
    new=$((old + 1))
    O="$DICT_DIR/gen/$old"
    N="$DICT_DIR/gen/$new"
    [ -d "$O" ] || O=""
    rm -rf "$N" 2>/dev/null
    mkdir -p "$N/books" 2>/dev/null || stopped 0

    # 1. The pen's own, with no network. The journal goes with the copy, so SQLite
    #    can roll back a write that was in progress; a copy that fails its check is
    #    left until the next minute, as sync_lookups.sh does.
    copy="$WORK/dict-db.copy"
    rm -f "$copy" "$copy-journal"
    [ -f "$STOCK_DB" ] || stopped 0
    [ -f "$STOCK_DB-journal" ] && cp -f "$STOCK_DB-journal" "$copy-journal" 2>/dev/null
    cp -f "$STOCK_DB" "$copy" 2>/dev/null || stopped 0
    [ "$("$SQLITE3" "$copy" 'pragma integrity_check' 2>/dev/null)" = "ok" ] || stopped 0
    # The pen's own last 30 lookups, a word a line as the hub folds them. The
    # detail is what the hub makes of a row (records.py, _pen_detail): the
    # translation when it is one, else the senses joined by ；.
    text=$(clean "display")
    detail=$(clean "detail")
    "$SQLITE3" -bail "$copy" >"$N/local.tsv" 2>/dev/null <<SQL || stopped 0
create temp table h as
    select id, display, createTime, description from history_table
    where case when json_valid(description) then coalesce(json_extract(description, '\$.type'), '') else '' end <> 'sentence'
    order by id desc limit $LOCAL_MAX;
select $text || char(9) || replace(substr(coalesce(createTime, ''), 1, 19), 'T', ' ') || char(9) || times || char(9) || $detail
from (
    select display, createTime, times, top,
           case when not json_valid(coalesce(description, '')) then ''
                else coalesce(case when typeof(json_extract(description, '\$.translation')) = 'text'
                                   then nullif(json_extract(description, '\$.translation'), display) end,
                              coalesce((select group_concat(trim(coalesce(json_extract(u.value, '\$.pos'), '')) || ' ' || v.value, '；')
                                        from json_each(description, '\$.data') e, json_each(e.value, '\$.content') b,
                                             json_each(b.value, '\$.usual') u, json_each(u.value, '\$.values') v
                                        where typeof(v.value) = 'text' and trim(v.value) <> ''), ''))
           end as detail
    from (select display, createTime, description, count(*) as times, max(id) as top
          from h where coalesce(display, '') <> '' group by lower(display)))
order by top;
SQL
    rm -f "$copy" "$copy-journal"
    # What the hub gave is carried, until this sync has newer. dict.tsv is the one
    # file written into again (the dictionary's answers are appended), so it is copied.
    for f in words.tsv books.tsv dict.tsv; do
        if [ -n "$O" ] && [ -f "$O/$f" ]; then
            if [ "$f" = dict.tsv ]; then cp -f "$O/$f" "$N/$f" || stopped 0; else carry "$O/$f" "$N/$f" || stopped 0; fi
        else
            : >"$N/$f"
        fi
    done
    for f in "$O"/books/*.tsv; do
        [ -f "$f" ] || continue
        carry "$f" "$N/books/${f##*/}" || stopped 0
    done

    # Without the hub (no credentials, or one that does not answer) the network
    # steps are skipped: the pen's own data is published with the lists it had,
    # and the state says away.
    if ! home; then
        ask_dict || stopped 1
        use_generation || stopped 1
        state away 1 "$N"
        return 0
    fi

    # 2. The marks after the cursor, in batches of 50 lines. Only a whole mark
    #    (ISMARK) is sent to the hub; any other line is copied to results-bad.jsonl
    #    as it is and passed. The marks the hub names in taken and rejected are
    #    passed too, and a rejected one is copied to results-bad.jsonl with its
    #    reason. The others are retried next time. A 404 is the hub before its
    #    release took marks.
    cursor=$(cat "$CURSOR" 2>/dev/null)
    digits "$cursor" || cursor=0
    total=$({ results_imports; printf '%s\n' '.mode list
select count(*) from raw;'; } | "$SQLITE3" :memory: 2>/dev/null)
    digits "$total" || total=0
    reply="$WORK/dict-reply.$$"
    marks="$WORK/dict-marks.$$"
    while [ "$cursor" -lt "$total" ]; do
        end=$((cursor + BATCH))
        [ "$end" -le "$total" ] || end=$total
        size=$((end - cursor))
        { results_imports; printf '%s\n' ".mode list
select json_object('marks', json(coalesce((select json_group_array(json(raw.line)) from raw where raw.rowid - 1 >= $cursor and raw.rowid - 1 < $end and $ISMARK), '[]')));"; } | "$SQLITE3" :memory: >"$WORK/dict-body.$$" 2>/dev/null
        code=$("$CURL" -4 -s --connect-timeout 2 -m 20 -o "$reply" -w '%{http_code}' \
            -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
            --data-binary @"$WORK/dict-body.$$" "$URL/api/pen/dictation/results" 2>/dev/null </dev/null)
        case "$code" in
            200) ;;
            404) break ;;
            *) stopped 1 ;;
        esac
        rm -f "$marks"
        rj="cast(readfile('$reply') as text)"
        { results_imports; printf '%s\n' "create table reply(j);
insert into reply select $rj where json_valid($rj) and json_extract($rj, '\$.ok') = 1;
create table line(n, j, mark); insert into line select rowid - 1, line, $ISMARK from raw where rowid - 1 >= $cursor and rowid - 1 < $end;
create index line_n on line(n);
create table taken(id); insert into taken select value from json_each((select j from reply), '\$.taken');
create table rej(id, error); insert into rej select json_extract(value, '\$.id'), coalesce(json_extract(value, '\$.error'), '') from json_each((select j from reply), '\$.rejected');
create index taken_id on taken(id);
create index rej_id on rej(id, error);"
        } | "$SQLITE3" -bail "$marks" 2>/dev/null || stopped 1
        [ "$("$SQLITE3" "$marks" 'select count(*) from reply' 2>/dev/null)" = 1 ] || stopped 1
        # passed: the lines up to the first the hub said nothing of. A line that
        # is no mark is passed as it is.
        passed=$("$SQLITE3" "$marks" "select count(*) from line where n < coalesce((select min(n) from line l where l.mark and not exists (select 1 from taken where taken.id = json_extract(l.j, '\$.id')) and not exists (select 1 from rej where rej.id = json_extract(l.j, '\$.id'))), $end)" 2>/dev/null)
        digits "$passed" || passed=0
        [ "$passed" -gt 0 ] || break
        # The lines that are no mark, as they are, with why they were kept back.
        k=$("$SQLITE3" "$marks" "select count(*) from line where n < $((cursor + passed)) and not mark" 2>/dev/null)
        digits "$k" || k=0
        if [ "$k" -gt 0 ]; then
            "$SQLITE3" "$marks" "select json_object('line', json_quote(j), 'error', 'not a mark') from line where n < $((cursor + passed)) and not mark order by n" >>"$DICT_DIR/results-bad.jsonl" 2>/dev/null
            bad=$((bad + k))
        fi
        k=$("$SQLITE3" "$marks" "select count(*) from line l where n < $((cursor + passed)) and l.mark and exists (select 1 from taken where taken.id = json_extract(l.j, '\$.id'))" 2>/dev/null)
        digits "$k" || k=0
        sent=$((sent + k))
        k=$("$SQLITE3" "$marks" "select count(*) from line l where n < $((cursor + passed)) and l.mark and exists (select 1 from rej where rej.id = json_extract(l.j, '\$.id'))" 2>/dev/null)
        digits "$k" || k=0
        bad=$((bad + k))
        "$SQLITE3" "$marks" "select json_set(l.j, '\$.error', (select error from rej where rej.id = json_extract(l.j, '\$.id'))) from line l where n < $((cursor + passed)) and l.mark and exists (select 1 from rej where rej.id = json_extract(l.j, '\$.id')) order by n" >>"$DICT_DIR/results-bad.jsonl" 2>/dev/null
        cursor=$((cursor + passed))
        echo "$cursor" >"$CURSOR.tmp" 2>/dev/null && mv -f "$CURSOR.tmp" "$CURSOR"
        [ "$passed" -eq "$size" ] || break
    done
    rm -f "$reply" "$marks" "$WORK/dict-body.$$"

    # 3. The word books, and each book whose updated moved. A 404 is the hub before
    #    its release: the generation keeps the books it had. A book the hub no
    #    longer lists is gone with this directory: only its books were carried.
    books="$WORK/dict-books.$$"
    get /api/pen/wordbooks "$books"
    case $? in
        0) ;;
        1) books="" ;;
        *) stopped 2 ;;
    esac
    if [ -n "$books" ]; then
        oldbooks=/dev/null
        [ -z "$O" ] || [ ! -f "$O/books.tsv" ] || oldbooks="$O/books.tsv"
        bname=$(clean "json_extract(value, '\$.name')")
        "$SQLITE3" -bail :memory: >"$WORK/dict-index.$$" 2>/dev/null <<SQL || stopped 2
.mode tabs
create table old(id, name, updated, count);
.import $oldbooks old
.mode list
select json_extract(value, '\$.id') || char(9) || $bname || char(9) || coalesce(json_extract(value, '\$.updated'), '') || char(9)
       || case when o.id is not null and o.updated = coalesce(json_extract(value, '\$.updated'), '') then 'keep' else 'fetch' end
from json_each(cast(readfile('$books') as text), '\$.books') h
left join old o on o.id = json_extract(value, '\$.id')
where json_extract(value, '\$.id') glob 'wb-[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'
order by key;
SQL
        : >"$N/books.tsv.new"
        btext=$(clean "json_extract(value, '\$.text')")
        bhint=$(clean "coalesce(json_extract(value, '\$.hint'), '')")
        while IFS="$TAB" read -r bid bname updated what; do
            [ -n "$bid" ] || continue
            if [ "$what" = keep ] && [ -f "$O/books/$bid.tsv" ]; then
                :   # carried above, its updated not having moved
            else
                get "/api/pen/wordbooks/$bid" "$WORK/dict-book.$$"
                [ $? = 0 ] || stopped 2
                "$SQLITE3" -bail :memory: >"$N/books/$bid.tsv.new" 2>/dev/null <<SQL || stopped 2
select $btext || char(9) || $bhint
from json_each(cast(readfile('$WORK/dict-book.$$') as text), '\$.book.entries')
order by key;
SQL
                mv -f "$N/books/$bid.tsv.new" "$N/books/$bid.tsv" || stopped 2
            fi
            printf '%s\t%s\t%s\t%s\n' "$bid" "$bname" "$updated" "$(wc -l <"$N/books/$bid.tsv" 2>/dev/null | tr -d ' ')" >>"$N/books.tsv.new"
        done <"$WORK/dict-index.$$"
        # A book the hub no longer lists goes with this generation: its file is
        # not carried into the next one, and here it is taken out, so that no
        # round opens a deleted book by its id.
        for f in "$N"/books/*.tsv; do
            [ -f "$f" ] || continue
            bid=${f##*/}
            bid=${bid%.tsv}
            cut -f1 "$N/books.tsv.new" | grep -qx "$bid" || rm -f "$f"
        done
        mv -f "$N/books.tsv.new" "$N/books.tsv" || stopped 2
    fi

    # 4. The looked-up words, in one request: the list is put in order again for
    #    every request, so two pages of it can miss a word and repeat another.
    get "/api/words?limit=100000" "$WORK/dict-words.$$"
    [ $? = 0 ] || stopped 3
    wtext=$(clean "json_extract(value, '\$.text')")
    wdetail=$(clean "coalesce(json_extract(value, '\$.detail'), '')")
    "$SQLITE3" -bail :memory: >"$N/words.tsv.new" 2>/dev/null <<SQL || stopped 3
select $wtext || char(9) || replace(substr(coalesce(json_extract(value, '\$.last_seen'), ''), 1, 19), 'T', ' ') || char(9) || coalesce(json_extract(value, '\$.times'), 1) || char(9) || $wdetail
from json_each(cast(readfile('$WORK/dict-words.$$') as text), '\$.words')
order by key;
SQL
    mv -f "$N/words.tsv.new" "$N/words.tsv" || stopped 3

    # The dictionary is asked now, once, with every text of the generation known.
    ask_dict || stopped 4

    # 5. CURRENT is written last.
    use_generation || stopped 4
    state done 5 "$N"
    rm -f "$WORK/dict-books.$$" "$WORK/dict-index.$$" "$WORK/dict-book.$$" "$WORK/dict-words.$$"
    return 0
}

# ---- the verbs ----

# locked <function>: under the session's lock, one verb at a time; the function's answer is the verb's
locked() { ( "$FLOCK" -x 9 || fail no_disk; "$@" ) 9>>"$DICT_DIR/session.lock"; }

kind="${1:-}"
mkdir -p "$WORK" "$DICT_DIR" 2>/dev/null
[ -d "$DICT_DIR" ] || fail no_disk
# The body is taken once. The hook leaves a verb's .in file where it is when a
# request comes with no body, so a verb that read the file again did what it
# had done before (2026-12-17): the file is moved out of the way here, read
# from there, and goes when this command ends.
IN=""
TAKEN=""
if [ -f "$WORK/$kind.in" ]; then
    TAKEN="$WORK/$kind.$$.in"
    mv -f "$WORK/$kind.in" "$TAKEN" 2>/dev/null && IN="$TAKEN"
fi
trap '[ -z "$TAKEN" ] || rm -f "$TAKEN"' EXIT

case "$kind" in
    cards-book) locked do_cards ;;
    dict-sync)
        ( trap '' HUP; exec "$0" sync ) >/dev/null 2>&1 </dev/null &
        answer "{\"ok\":true,\"frame\":$(frame_or_null)}"
        ;;
    dict-state)
        do_state
        ;;
    dict-sources) locked do_sources ;;
    dict-prefs)
        do_prefs
        ;;
    dict-open) locked do_open ;;
    dict-resume) locked do_resume ;;
    dict-next) locked do_next ;;
    dict-say) locked do_say ;;
    dict-hint) locked do_hint ;;
    dict-pause) locked do_pause ;;
    dict-continue) locked do_continue ;;
    dict-end) locked do_end ;;
    dict-mark) locked do_mark ;;
    dict-back) locked do_back ;;
    dict-again) locked do_again ;;
    dict-leave) locked do_leave ;;
    dict-close) locked do_close ;;
    sync)
        (   # one at a time, and never for long
            "$FLOCK" -n 8 || exit 0
            sync_all
        ) 8>>"$DICT_DIR/sync.lock" >/dev/null 2>&1 </dev/null
        ;;
    *)
        fail unknown_verb
        ;;
esac
