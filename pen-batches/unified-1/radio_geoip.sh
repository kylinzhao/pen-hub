#!/bin/sh
# radio_geoip.sh [<file with myip.ipip.net's answer> [<file with cip.cc's
# answer>]] — the city the pen is in, by its public address, as one JSON
# line. One file is read with both parsers.
# line: {"ok":true,"city":"bj","name":"北京"}, or
# {"ok":false,"error":"geo_failed","city":"nat","name":"全国"} when no
# service told. A city the directory does not have is 全国 too.
#
# With files it reads those (the tests, and a probe on the pen). Without it
# asks myip.ipip.net first and cip.cc only when the first gave no city, 4 s
# each, and keeps what it found in $WORK/radio-geo.json for an hour.
#
# The first service answers "当前 IP：1.2.3.4  来自于：中国 北京 北京 移动"
# or "来自于：中国 黑龙江 哈尔滨 电信": the city is the second word after
# 中国. The second answers "地址\t: 中国  北京  北京": the last word, 市 cut.
# Variables the sourced radio_lib.sh sets are read here; shellcheck cannot see that.
# shellcheck disable=SC2154
set -u

UNIFIED="$(cd "$(dirname "$0")" && pwd)"
. "$UNIFIED/radio_lib.sh"
r_init

city_ipip() { # <file>: the city's name in Chinese
    awk '
        {
            p = index($0, "来自于"); if (!p) next
            line = substr($0, p + length("来自于"))
            if (index(line, "：") == 1) line = substr(line, 1 + length("："))
            if (substr(line, 1, 1) == ":") line = substr(line, 2)
            c = index(line, "中国"); if (c) line = substr(line, c + length("中国"))
            n = split(line, t, " ")
            if (n >= 2) print t[2]; else if (n == 1) print t[1]
            exit
        }' "$1"
}

city_cip() { # <file>: the city's name in Chinese
    awk '
        substr($0, 1, length("地址")) == "地址" {
            line = substr($0, index($0, ":") + 1)
            c = index(line, "中国"); if (c) line = substr(line, c + length("中国"))
            n = split(line, t, " ")
            if (n > 0) { city = t[n]; sub(/市$/, "", city); print city }
            exit
        }' "$1"
}

answer() { # <city name, or nothing>: one JSON line
    r_city_id=nat r_city_zh=全国
    [ -z "$1" ] || r_city_by_name "$1"
    if [ -z "$1" ]; then
        printf '{"ok":false,"error":"geo_failed","city":"%s","name":"%s"}\n' "$r_city_id" "$r_city_zh"
    else
        printf '{"ok":true,"city":"%s","name":"%s"}\n' "$r_city_id" "$r_city_zh"
    fi
}

cache="$W/radio-geo.json"
if [ -n "${1:-}" ]; then
    city=$(city_ipip "$1")
    [ -n "$city" ] || [ -z "${2:-}" ] || city=$(city_cip "$2")
    [ -n "$city" ] || city=$(city_cip "$1")
    answer "$city"
    exit 0
fi

now=$(date +%s)
city=""
if [ -r "$cache" ]; then
    read -r line <"$cache" || line=""
    r_jget "$line" city && r_cached="$r_out" || r_cached=""
    r_jget "$line" at && r_at="$r_out" || r_at=0
    case "$r_at" in ''|*[!0-9]*) r_at=0 ;; esac
    if [ -n "$r_cached" ] && [ "$((now - r_at))" -lt 3600 ] && [ "$((now - r_at))" -ge 0 ]; then
        city="$r_cached"
    fi
fi
if [ -z "$city" ]; then
    first="$W/radio-geo-1.tmp"
    second="$W/radio-geo-2.tmp"
    curl -4 -s -m 4 -o "$first" http://myip.ipip.net 2>/dev/null
    city=$(city_ipip "$first")
    if [ -z "$city" ]; then
        curl -4 -s -m 4 -H 'User-Agent: curl/7.58' -o "$second" http://cip.cc 2>/dev/null
        city=$(city_cip "$second")
    fi
    rm -f "$first" "$second"
    if [ -n "$city" ]; then
        printf '{"city":"%s","at":%s}\n' "$city" "$now" >"$cache.tmp" && mv -f "$cache.tmp" "$cache"
    fi
fi
answer "$city"
