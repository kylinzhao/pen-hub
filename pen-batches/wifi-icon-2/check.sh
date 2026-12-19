# Runs on the pen with $b holding the staged files in RAM, flat: the picture
# is a real PNG of the fan, not the corner speck it replaces.
head -c 8 "$b/sig-wifi.png" | od -A n -t x1 | grep -q "89 50 4e 47 0d 0a 1a 0a" || { echo "not a PNG"; exit 1; }
[ "$(wc -c <"$b/sig-wifi.png" | tr -d ' ')" -gt 400 ] || { echo "the picture is stub-sized"; exit 1; }
echo "staged sig-wifi.png: $(sha256sum "$b/sig-wifi.png" | cut -c1-16), $(wc -c <"$b/sig-wifi.png" | tr -d ' ') bytes"
