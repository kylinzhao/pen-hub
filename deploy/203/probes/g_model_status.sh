# Is the speech model download on the home server finished?
R=$HOME/pen-hub
echo "fetch process: $(pgrep -fl fetch_sensevoice | head -1 || echo none)"
ls -l $R/shared/models/sensevoice 2>/dev/null | awk '{print $5, $9}' | tail -4
echo "--- log tail"
tail -5 $R/shared/logs/fetch_sensevoice.log 2>/dev/null | cut -c1-120
echo "--- sha256"
shasum -a 256 $R/shared/models/sensevoice/model.int8.onnx $R/shared/models/sensevoice/tokens.txt 2>/dev/null | cut -c1-80
