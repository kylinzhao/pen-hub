# bootstrap on the home server: the project directory and the speech model.
# Everything of this project lives under ~/pen-hub. The model download runs in the
# background and writes shared/logs/fetch_sensevoice.log; probes/g_model_status.sh reports on it.
set -e
R=$HOME/pen-hub
mkdir -p $R/shared/models $R/shared/data $R/shared/certs $R/shared/logs $R/incoming $R/releases
curl -fsS -m 60 -o $R/shared/fetch_sensevoice.py http://192.168.50.185:9073/fetch_sensevoice.py
if [ -f $R/shared/models/sensevoice/tokens.txt ] && [ -f $R/shared/models/sensevoice/model.int8.onnx ]; then
  echo "model already present: $(ls -l $R/shared/models/sensevoice | awk '{print $5, $9}' | tail -2 | tr '\n' ' ')"
else
  nohup python3 $R/shared/fetch_sensevoice.py $R/shared/models/sensevoice >$R/shared/logs/fetch_sensevoice.log 2>&1 &
  echo "model fetch started in the background, pid $!"
fi
ls $R $R/shared | tr '\n' ' '
