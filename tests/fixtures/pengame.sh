#!/bin/sh
# tests/fixtures/pengame.sh: pengame for a Mac that has no pen (the scores the
# engine's tests play are in tests/fixtures/pengame/). The tests of
# games_once.sh and the Mac previews run the helper with GAME=this file. It takes
# the engine's words as games.md §4 gives them and keeps their shape:
#
#   pengame run score=FILE [latency=150] [o=STATE] [grab=1] [keys=…] [fast=1]
#   pengame calib [bpm=100] [seconds=10] [latency=150] [o=STATE]
#   pengame health
#
# `run` reads the score (sqlite3 and JSON1, as the helpers read a body), writes a
# state every 33 ms from the real clock until the done phase and half a second of
# tail, then the last state with ended "ok" and exits 0. SIGTERM writes ended
# "quit" and exits 0. No key is read and no sound is made: the verdicts follow
# PENGAME_STUB_SCRIPT, digits cycled through the judged notes.
#
#   PENGAME_STUB_SCRIPT=1,1,2,3   1 perfect, 2 good, 3 miss, cycled (1,1,2,1,1,3)
#   PENGAME_STUB_END=ok|quit|crash   how a run ends by itself (ok); quit at half
#                                 way, crash at the first miss, as a line score does
#   PENGAME_STUB_FAST=1           a beat in 40 ms whatever the bpm, a tail of 100 ms
#   PENGAME_STUB_T=abs|rel        whether the state's t counts the count-in (abs)
#   PENGAME_STUB_CALIB=n,mean,sd  what calib counts (nine presses in ten beats,
#                                 23 ms early, a spread of 41 ms)
#   PENGAME_STUB_LOG=FILE         a line at the start with the words it was
#                                 given, then "start|term|end <pid> <ms>" as they
#                                 happen: the helper's command line and the order
#                                 of a stop are read there
set -u

cmd="${1:-}"
shift
words="$*"

clock() { # the wall clock the page's Date.now() reads, in milliseconds
    sqlite3 :memory: "select cast((julianday('now') - 2440587.5) * 86400000 as integer)" 2>/dev/null
}

say() { # say <word>: a line to the log, with this pid and the clock
    [ -n "$log" ] || return 0
    echo "$1 $$ $(clock)" >>"$log"
}

mb3() { # millibeats as a decimal with three places, a minus in front allowed
    if [ "$1" -lt 0 ]
    then printf -- '-%d.%03d' "$(((-$1) / 1000))" "$(((-$1) % 1000))"
    else printf '%d.%03d' "$(($1 / 1000))" "$(($1 % 1000))"
    fi
}

put() { # put <state file> <one line>: whole, through a temporary name
    printf '%s\n' "$2" >"$1.tmp" && mv -f "$1.tmp" "$1"
}

whole() { # whole <value> <default>: the value when it is a whole number, else the default
    case "$1" in ''|*[!0-9]*) echo "$2" ;; *) echo "$1" ;; esac
}

log="${PENGAME_STUB_LOG:-}"
fast="${PENGAME_STUB_FAST:-}"
score=""; out=""; bpm=""; seconds=""
for a in "$@"; do
    case "$a" in
        score=*) score="${a#score=}" ;;
        o=*) out="${a#o=}" ;;
        bpm=*) bpm="${a#bpm=}" ;;
        seconds=*) seconds="${a#seconds=}" ;;
        fast=1) fast=1 ;;
    esac
done

case "$cmd" in
    health)
        printf '{"ok":true,"pengame":"stub-0.1"}\n'
        ;;
    calib)
        out="${out:-/tmp/vibewand-pen-cmd/game-calib.json}"
        bpm="$(whole "${bpm:-100}" 100)"
        seconds="$(whole "${seconds:-10}" 10)"
        calib="${PENGAME_STUB_CALIB:-$((seconds * bpm * 9 / 600)),-23,41}"
        [ -n "$fast" ] && seconds=1
        trap 'trap - TERM; say term; exit 0' TERM
        put "$out" '{"ok":true,"done":false}'
        [ -z "$log" ] || echo "words calib $words" >>"$log"
        say start
        start=$(clock)
        end=$((start + seconds * 1000))
        while [ "$(clock)" -lt "$end" ]; do
            sleep 0.1
        done
        put "$out" "{\"ok\":true,\"done\":true,\"n\":${calib%%,*},\"mean\":$(echo "$calib" | cut -d, -f2),\"sd\":${calib##*,}}"
        trap - TERM
        say end
        ;;
    run)
        [ -n "$score" ] && [ -r "$score" ] || { echo "pengame stub: no score $score" >&2; exit 2; }
        out="${out:-/tmp/vibewand-pen-cmd/game.json}"
        # The score, read once: H its head (bpm, the count-in, the length, the
        # kind), N a judged note's time in millibeats from the first beat after
        # the count-in, in the score's order, P a phase.
        body="cast(readfile('$score') as text)"
        rows="$(sqlite3 :memory: "with s as (select $body j)
            select 'H ' || json_extract(j, '\$.bpm') || ' ' || json_extract(j, '\$.countin') || ' ' || json_extract(j, '\$.len') || ' ' || coalesce(json_extract(j, '\$.kind'), 'lanes') from s
            union all select 'N ' || cast(json_extract(n.value, '\$[0]') * 1000 as integer) from s, json_each(s.j, '\$.notes') n where (json_extract(n.value, '\$[6]') & 1) <> 0
            union all select 'P ' || cast(json_extract(p.value, '\$[0]') * 1000 as integer) || ' ' || json_extract(p.value, '\$[1]') from s, json_each(s.j, '\$.phases') p" 2>/dev/null)"
        case "$rows" in H\ *) ;; *) echo "pengame stub: $score is not a score" >&2; exit 2 ;; esac
        bpm=100; countin=4; len=16; kind=lanes; judged=""; phases=""
        while read -r tag a b c d; do
            case "$tag" in
                H) bpm="$(whole "$a" 100)"; countin="$(whole "$b" 4)"; len="$(whole "$c" 16)"; kind="$d" ;;
                N) if [ -n "$judged" ]; then judged="$judged $a"; else judged="$a"; fi ;;
                P) if [ -n "$phases" ]; then phases="$phases $a:$b"; else phases="$a:$b"; fi ;;
            esac
        done <<EOF
$rows
EOF
        [ "$bpm" -gt 0 ] || bpm=100
        set -- $judged
        total=$#
        zeros=""
        n=0
        while [ "$n" -lt "$total" ]; do zeros="0$zeros"; n=$((n + 1)); done
        script="$(echo "${PENGAME_STUB_SCRIPT:-112113}" | tr -d ,)"
        case "$script" in ''|*[!0-9]*) script=112113 ;; esac
        end="${PENGAME_STUB_END:-ok}"
        if [ "${PENGAME_STUB_T:-abs}" = rel ]; then torigin=$((countin * 1000)); else torigin=0; fi
        if [ -n "$fast" ]; then gw=140; tail_mb=2500; else gw=$((140 * bpm / 60)); tail_mb=$((500 * bpm / 60)); fi

        state() { # state <phase> <ended>: the engine's one line of §4, the last two once ended
            ts="$(mb3 "$((mb - torigin))")"
            xs=0
            if [ "$kind" = line ]; then xs="$(mb3 "$x")"; fi
            line="{\"seq\":$seq,\"t\":$ts,\"w\":$now,\"phase\":\"$1\",\"notes\":\"$head$tail\",\"combo\":$combo,\"max_combo\":$max_combo,\"score\":$score,\"mult\":$mult,\"perfect\":$perfect,\"good\":$good,\"miss\":$miss,\"early\":$early,\"late\":$late,\"last\":{\"i\":$last_i,\"j\":$last_j,\"d\":$last_d},\"hits\":[${hits#,}],\"x\":$xs,\"ended\":\"$2\",\"total\":$total"
            if [ -n "$2" ]; then
                acc=0
                if [ "$total" -gt 0 ]; then acc=$(( (perfect * 1000 + good * 500) / total )); fi
                grade=D
                [ "$acc" -lt 650 ] || grade=C
                [ "$acc" -lt 800 ] || grade=B
                [ "$acc" -lt 900 ] || grade=A
                [ "$acc" -lt 950 ] || grade=S
                line="$line,\"acc\":$(mb3 "$acc"),\"grade\":\"$grade\""
            fi
            put "$out" "$line}"
        }

        trap 'say term; quit=1' TERM
        quit=0; seq=0; closed=0; head=""; tail="$zeros"; perfect=0; good=0; miss=0
        combo=0; max_combo=0; mult=1; score=0; early=0; late=0; x=0; crashed=""
        last_i=0; last_j=0; last_d=0; hits=""; had=0
        [ -z "$log" ] || echo "words run $words" >>"$log"
        say start
        start=$(clock)
        due=$start
        while :; do
            due=$((due + 33))
            now=$(clock)
            if [ -n "$fast" ]; then mb=$(((now - start) * 25)); else mb=$(((now - start) * bpm / 60)); fi
            rel=$((mb - countin * 1000))
            seq=$((seq + 1))
            phase=countin
            for p in $phases; do
                if [ "${p%%:*}" -le "$mb" ]; then phase="${p#*:}"; fi
            done
            # The judged notes whose window has closed each take a verdict
            while [ -n "$judged" ]; do
                at="${judged%% *}"
                [ "$((at + gw))" -le "$rel" ] || break
                if [ "$judged" = "$at" ]; then judged=""; else judged="${judged#* }"; fi
                j="${script%"${script#?}"}"
                script="${script#?}$j"
                head="$head$j"
                tail="${tail#0}"
                closed=$((closed + 1))
                last_i=$((closed - 1))
                last_j="$j"
                last_d=0
                case "$j" in
                    1|2)
                        if [ "$j" = 1 ]; then perfect=$((perfect + 1)); else good=$((good + 1)); fi
                        combo=$((combo + 1))
                        if [ "$closed" -eq "$((closed / 2 * 2))" ]; then last_d=18; late=$((late + 1)); else last_d=-12; early=$((early + 1)); fi
                        if [ "$j" = 2 ]; then if [ "$last_d" -gt 0 ]; then last_d=62; else last_d=-71; fi; fi
                        hits="$hits,$(mb3 "$at")"
                        had=$((had + 1))
                        if [ "$had" -gt 12 ]; then hits="${hits#*,}"; had=12; fi ;;
                    3) combo=0; miss=$((miss + 1)); [ "$end" = crash ] && crashed=1 ;;
                esac
                if [ "$combo" -gt "$max_combo" ]; then max_combo=$combo; fi
                mult=1
                case "$j:$kind" in
                    1:lanes) mult=$((1 + combo / 10)); [ "$mult" -lt 4 ] || mult=4; score=$((score + 100 * mult)) ;;
                    2:lanes) mult=$((1 + combo / 10)); [ "$mult" -lt 4 ] || mult=4; score=$((score + 50 * mult)) ;;
                    1:echo) score=$((score + 2)) ;;
                    2:echo) score=$((score + 1)) ;;
                esac
            done
            if [ "$kind" = line ]; then
                x=$rel
                [ "$x" -gt 0 ] || x=0
                [ "$x" -le $((len * 1000)) ] || x=$((len * 1000))
                score=$((x / 1000))
            fi
            ended=""
            if [ -n "$crashed" ]; then ended=crash
            elif [ "$phase" = done ] && [ "$mb" -ge $((countin * 1000 + len * 1000 + tail_mb)) ]; then ended=ok
            elif [ "$end" = quit ] && [ "$mb" -ge $((countin * 1000 + len * 500)) ]; then ended=quit
            fi
            if [ "$quit" = 1 ]; then ended=quit; fi
            state "$phase" "$ended"
            [ -z "$ended" ] || break
            rest=$((due - $(clock)))
            if [ "$rest" -gt 0 ]; then sleep "$(printf '%d.%03d' "$((rest / 1000))" "$((rest % 1000))")"; fi
        done
        trap - TERM
        say end
        ;;
    *)
        echo "usage: pengame run|calib|health" >&2
        exit 2
        ;;
esac
