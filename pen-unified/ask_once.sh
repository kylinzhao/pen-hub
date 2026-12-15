#!/bin/sh
# ask_once.sh "<question>" — standalone pen-side AI brain with Tencent WSA web search.
#
#   1. At home (192.168.50.203 reachable): forwards to the home revival gateway
#      (小思 Hermes first, GLM fallback on 203).
#   2. Away from home (203 unreachable, GLM_API_KEY in cloud.env): calls GLM
#      Anthropic Messages API directly (`glm-4.5-air`) with the grade-4 child prompt
#      and an on-demand `web_search` tool backed by Tencent WSA SearchPro
#      (`https://api.wsa.cloud.tencent.com/SearchPro`, when TENCENTCLOUD_WSA_APIKEY
#      is configured). Only searches when the model asks for live info.
#   Prints one JSON line: {"ok":true,"text":"...","searched":false,"source":"glm"|"hub"}
#   Set ASK_SPEAK=1 to speak the answer aloud on the pen (speak_once.sh).
set -u

VW_DIR=/userdata/vibewand
UNIFIED="$(cd "$(dirname "$0")" && pwd)"
WORK=/tmp/vibewand-ask-once
CLOUD_ENV="${PEN_HUB_CLOUD_ENV:-$VW_DIR/cloud.env}"
MAX_CHARS="${ASK_MAX_CHARS:-200}"
SPEAK="${ASK_SPEAK:-0}"

mkdir -p "$WORK" 2>/dev/null

GLM_API_KEY=""
GLM_BASE_URL="https://open.bigmodel.cn/api/anthropic"
GLM_MODEL="glm-4.5-air"
TENCENTCLOUD_WSA_APIKEY=""
if [ -r "$CLOUD_ENV" ]; then
    . "$CLOUD_ENV"
fi

question="${1:-}"
[ -n "$question" ] || question=$(cat)
if [ -z "$question" ]; then
    printf '{"ok":false,"text":"","searched":false,"error":"empty_question"}\n'
    exit 0
fi

printf '%s' "$question" >"$WORK/q.txt"

speak_async() {
    [ "$SPEAK" = "1" ] || return 0
    txt="$1"
    [ -n "$txt" ] && [ -x "$UNIFIED/speak_once.sh" ] || return 0
    sh "$UNIFIED/stop_speech.sh"
    "$UNIFIED/speak_once.sh" "$txt" >/dev/null 2>&1 </dev/null &
}

emit_answer() {
    ok_flag="$1"
    searched_flag="$2"
    src="$3"
    err="$4"
    sqlite3 :memory: "select json_object(
        'ok', case when $ok_flag = 1 then json('true') else json('false') end,
        'text', substr(trim(coalesce(cast(readfile('$WORK/ans.txt') as text), ''), ' ' || char(10) || char(13)), 1, $MAX_CHARS),
        'searched', case when $searched_flag = 1 then json('true') else json('false') end,
        'source', '$src',
        'error', '$err'
    )"
}

# 1. Try home server 192.168.50.203 first when on home LAN.
cfg() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "$VW_DIR/config.json" 2>/dev/null | head -1; }
HUB_HOST=$(cfg host_ips | sed -n 's/.*"\([0-9.]*\)".*/\1/p')
[ -n "$HUB_HOST" ] || HUB_HOST="192.168.50.203"

if [ "$(curl -4 -s --connect-timeout 1 -m 2 -o /dev/null -w '%{http_code}' "http://$HUB_HOST/tr/wifi/test.do" 2>/dev/null)" = "204" ]; then
    sqlite3 :memory: >"$WORK/hub_req.json" "select json_object('query_text', cast(readfile('$WORK/q.txt') as text))"
    code=$(curl -4 -s --connect-timeout 3 -m 30 \
      -o "$WORK/hub_resp.json" -w '%{http_code}' \
      -H 'Content-Type: application/json' \
      -H 'Host: tr.teemo.cn' \
      --data-binary @"$WORK/hub_req.json" \
      "http://$HUB_HOST/api/little/timo/qa" 2>/dev/null)
    if [ "$code" = "200" ] && [ -s "$WORK/hub_resp.json" ]; then
        sqlite3 :memory: "select coalesce(json_extract(cast(readfile('$WORK/hub_resp.json') as text), '\$.data.answer.answer_text'), '')" >"$WORK/ans.txt" 2>/dev/null
        txt=$(cat "$WORK/ans.txt")
        if [ -n "$txt" ]; then
            speak_async "$txt"
            emit_answer 1 0 "hub" ""
            exit 0
        fi
    fi
fi

# 2. Standalone GLM Anthropic API + optional Tencent WSA SearchPro tool.
if [ -z "$GLM_API_KEY" ]; then
    : >"$WORK/ans.txt"
    emit_answer 0 0 "none" "no_cloud_key"
    exit 0
fi

SYSTEM_PROMPT="你是一支词典笔里的大脑，拿笔的是一个小学四年级的孩子，大约十岁。你的回答会被读给孩子听：像一位亲切的大人那样，用口语化的中文直接回答，两三句话，总共不超过 ${MAX_CHARS} 个字。不要用 Markdown、表情符号和列表，也不要角色扮演，不要自称“臣”，也不要叫孩子“陛下”。不知道答案就老实说不知道。天气、今天日期、最新新闻这类会变的事，必须先调用 web_search 查资料再回答。"
printf '%s' "$SYSTEM_PROMPT" >"$WORK/sys.txt"

if [ -n "$TENCENTCLOUD_WSA_APIKEY" ]; then
    cat >"$WORK/tools.json" <<'EOF'
[{"name":"web_search","description":"联网搜索实时或最新信息（如今天天气、日期、新闻、实时价格等）。常识性百科问题不需要调用。","input_schema":{"type":"object","properties":{"query":{"type":"string","description":"中文搜索关键词"},"realtime":{"type":"boolean","description":"天气、股价、金价等实时权威信息填 true"}},"required":["query"]}}]
EOF
else
    printf '[]' >"$WORK/tools.json"
fi

sqlite3 :memory: >"$WORK/req1.json" "select json_object(
    'model', '$GLM_MODEL',
    'max_tokens', 320,
    'system', cast(readfile('$WORK/sys.txt') as text),
    'tools', json(cast(readfile('$WORK/tools.json') as text)),
    'messages', json_array(json_object('role', 'user', 'content', cast(readfile('$WORK/q.txt') as text)))
)"

# post_glm <request> <response>: one call to GLM. A refusal that passes is tried
# once more on a new connection, for GLM refused two asks in a row from the pen
# on 2026-12-15 (17:43, 17:45) and answered the same question a minute later;
# 401 and 403 are the key's own fault and are not tried again. The second call
# is the shorter one, so that both stay under the page's 40 s.
post_glm() {
    in_file="$1"
    out_file="$2"
    rm -f "$out_file"
    attempt=0
    code=000
    while [ "$attempt" -lt 2 ]; do
        attempt=$((attempt + 1))
        code=$(curl -4 -s --connect-timeout 6 -m $([ "$attempt" = 1 ] && echo 25 || echo 12) \
          -o "$out_file" -w '%{http_code}' \
          -H "x-api-key: $GLM_API_KEY" \
          -H 'anthropic-version: 2023-06-01' \
          -H 'Content-Type: application/json' \
          -H 'Expect:' \
          --data-binary @"$in_file" \
          "${GLM_BASE_URL%/}/v1/messages" 2>/dev/null)
        [ "$code" = "200" ] && [ -s "$out_file" ] && return 0
        case "$code" in
            401|403) return 1 ;;
        esac
    done
    return 1
}

if ! post_glm "$WORK/req1.json" "$WORK/resp1.json"; then
    : >"$WORK/ans.txt"
    emit_answer 0 0 "glm" "glm_failed"
    exit 0
fi

# Check whether GLM emitted a web_search tool_use block.
tool_id=$(sqlite3 :memory: "select coalesce(json_extract(value, '\$.id'), '') from json_each(cast(readfile('$WORK/resp1.json') as text), '\$.content') where json_extract(value, '\$.type') = 'tool_use' limit 1" 2>/dev/null)
searched=0
final_resp="$WORK/resp1.json"

if [ -n "$tool_id" ] && [ -n "$TENCENTCLOUD_WSA_APIKEY" ]; then
    searched=1
    sqlite3 :memory: "select coalesce(json_extract(value, '\$.input.query'), '') from json_each(cast(readfile('$WORK/resp1.json') as text), '\$.content') where json_extract(value, '\$.id') = '$tool_id' limit 1" >"$WORK/sq.txt" 2>/dev/null
    rt=$(sqlite3 :memory: "select case when json_extract(value, '\$.input.realtime') = 1 then 1 else 0 end from json_each(cast(readfile('$WORK/resp1.json') as text), '\$.content') where json_extract(value, '\$.id') = '$tool_id' limit 1" 2>/dev/null)
    [ "$rt" = "1" ] || rt=0

    sqlite3 :memory: >"$WORK/wsa_req.json" "select json_object('Query', cast(readfile('$WORK/sq.txt') as text), 'Cnt', 10, 'Mode', $rt)"
    wcode=$(curl -4 -s --connect-timeout 6 -m 15 \
      -o "$WORK/wsa_resp.json" -w '%{http_code}' \
      -H "Authorization: Bearer $TENCENTCLOUD_WSA_APIKEY" \
      -H 'Content-Type: application/json' \
      -H 'Expect:' \
      --data-binary @"$WORK/wsa_req.json" \
      "https://api.wsa.cloud.tencent.com/SearchPro" 2>/dev/null)

    if [ "$wcode" = "200" ] && [ -s "$WORK/wsa_resp.json" ]; then
        sqlite3 :memory: "select group_concat('[' || coalesce(json_extract(json(value), '\$.date'), '') || '] ' || coalesce(json_extract(json(value), '\$.title'), '') || ': ' || substr(coalesce(json_extract(json(value), '\$.passage'), json_extract(json(value), '\$.content'), ''), 1, 180), char(10)) from (select value from json_each(cast(readfile('$WORK/wsa_resp.json') as text), '\$.Response.Pages') limit 4)" >"$WORK/search_res.txt" 2>/dev/null
    else
        printf '搜索暂时不可用' >"$WORK/search_res.txt"
    fi

    sqlite3 :memory: >"$WORK/req2.json" "select json_object(
        'model', '$GLM_MODEL',
        'max_tokens', 320,
        'system', cast(readfile('$WORK/sys.txt') as text),
        'tools', json(cast(readfile('$WORK/tools.json') as text)),
        'messages', json_array(
            json_object('role', 'user', 'content', cast(readfile('$WORK/q.txt') as text)),
            json_object('role', 'assistant', 'content', json(json_extract(cast(readfile('$WORK/resp1.json') as text), '\$.content'))),
            json_object('role', 'user', 'content', json_array(
                json_object('type', 'tool_result', 'tool_use_id', '$tool_id', 'content', coalesce(cast(readfile('$WORK/search_res.txt') as text), '没有结果'))
            ))
        )
    )"
    if post_glm "$WORK/req2.json" "$WORK/resp2.json"; then
        final_resp="$WORK/resp2.json"
    fi
fi

sqlite3 :memory: "select replace(replace(coalesce(group_concat(json_extract(value, '\$.text'), ''), ''), char(10), ' '), char(13), '') from json_each(cast(readfile('$final_resp') as text), '\$.content') where json_extract(value, '\$.type') = 'text'" >"$WORK/ans.txt" 2>/dev/null
txt=$(cat "$WORK/ans.txt")
if [ -n "$txt" ]; then
    speak_async "$txt"
    emit_answer 1 "$searched" "glm" ""
else
    emit_answer 0 "$searched" "glm" "empty_answer"
fi
