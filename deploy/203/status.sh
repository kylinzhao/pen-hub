# deploy/203/status.sh — what runs on the home server. The evidence for brief R8.
# Read-only. The API token is read on the server and never printed.
R=$HOME/pen-hub
T=$(sed -n 's/^PEN_HUB_API_TOKEN=//p' $R/shared/env)
echo "release $(readlink $R/current | sed 's|.*/||')   $(date '+%F %T')"
launchctl list | grep 'com.zhaoliang.pen-hub' | awk '{print "launchd: " $3 " pid=" $1 " last-exit=" $2}'
echo "tcp: $(lsof -nP -iTCP -sTCP:LISTEN 2>/dev/null | awk '{print $9}' | grep -E ':(80|443|8766|8780|8783|8790)$' | sort -u | tr '\n' ' ')  udp: $(lsof -nP -iUDP 2>/dev/null | awk '{print $9}' | grep -E ':8767$' | sort -u | tr '\n' ' ')"
echo "hub /healthz: $(curl -s -m 5 http://127.0.0.1:8790/healthz)"
echo "hub /api/status: $(curl -s -m 5 -H "Authorization: Bearer $T" http://127.0.0.1:8790/api/status)"
echo "hub / : HTTP $(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:8790/)"
echo "gateway probe: HTTP $(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1/tr/wifi/test.do)"
echo "gateway health: $(curl -s -m 5 -H "Authorization: Bearer $T" http://127.0.0.1:80/health | cut -c1-240)"
for svc in hub gateway; do echo "--- $svc.log"; tail -4 $R/shared/logs/$svc.log 2>/dev/null | cut -c1-170; done
