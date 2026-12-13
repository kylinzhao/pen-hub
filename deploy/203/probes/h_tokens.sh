# tokens.txt did not download on the server (the mirror answered its range request with nothing); take it from the dev Mac.
R=$HOME/pen-hub/shared/models/sensevoice
curl -fsS -m 60 -o $R/tokens.txt http://192.168.50.185:9073/tokens.txt || { echo "fetch failed rc=$?"; exit 3; }
echo "tokens.txt $(wc -c <$R/tokens.txt | tr -d ' ') bytes sha256 $(shasum -a 256 $R/tokens.txt | cut -c1-64)"
