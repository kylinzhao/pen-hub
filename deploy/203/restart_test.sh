# deploy/203/restart_test.sh — do the two services come back on their own?
# Brief R8: launchd keeps them and they return after a restart. Each service is
# unloaded and loaded again the way launchd does it at login, then kicked the hard
# way. Read-only for everything else on the machine.
R=$HOME/pen-hub
T=$(sed -n 's/^PEN_HUB_API_TOKEN=//p' $R/shared/env)
U=$(id -u)
state() {
  launchctl list | grep 'com.zhaoliang.pen-hub' | awk '{print "  " $3 " pid=" $1 " last-exit=" $2}' | tr '\n' ';'
  echo
  echo "  tcp: $(lsof -nP -iTCP -sTCP:LISTEN 2>/dev/null | awk '{print $9}' | grep -E ':(80|443|8766|8780|8783|8790)$' | sort -u | tr '\n' ' ') udp: $(lsof -nP -iUDP 2>/dev/null | awk '{print $9}' | grep -E ':8767$' | sort -u | tr '\n' ' ')"
  echo "  hub /healthz: $(curl -s -m 5 http://127.0.0.1:8790/healthz)   gateway probe: HTTP $(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1/tr/wifi/test.do)   $(date '+%T')"
}
echo "before:"; state
for svc in hub gateway; do
  launchctl bootout gui/$U/com.zhaoliang.pen-hub.$svc 2>/dev/null || echo "  $svc was not loaded"
done
sleep 3
echo "after bootout, nothing of ours listening: $(lsof -nP -iTCP -sTCP:LISTEN 2>/dev/null | awk '{print $9}' | grep -cE ':(80|443|8766|8780|8783|8790)$') port(s)"
for svc in hub gateway; do
  launchctl bootstrap gui/$U $HOME/Library/LaunchAgents/com.zhaoliang.pen-hub.$svc.plist || echo "  bootstrap $svc failed"
done
sleep 25
echo "after bootstrap:"; state
for svc in hub gateway; do launchctl kickstart -k gui/$U/com.zhaoliang.pen-hub.$svc; done
sleep 25
echo "after kickstart -k:"; state
for svc in hub gateway; do echo "  $svc.log: $(tail -1 $R/shared/logs/$svc.log 2>/dev/null | cut -c1-110)"; done
