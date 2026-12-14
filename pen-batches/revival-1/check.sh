# Runs on the pen with $b holding the staged files in RAM.
echo "--- what /etc/hosts would gain:"
sed -n '/BEGIN VIBEWAND SOGOU REVIVAL/,/END VIBEWAND SOGOU REVIVAL/p' "$b/hosts"
echo "--- the CA bundle would grow from $(wc -c </etc/ssl/certs/ca-certificates.crt) to $(wc -c <"$b/ca-certificates.crt") bytes"
echo "--- the first line of the factory hosts file is kept: $(head -1 "$b/hosts")"
echo "--- files: $(ls "$b" | tr '\n' ' ')"
