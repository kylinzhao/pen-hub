# Runs on the pen with $b holding the staged file in RAM.
echo "staged libqthook.so: $(sha256sum "$b/libqthook.so" | cut -c1-16), $(wc -c <"$b/libqthook.so" | tr -d ' ') bytes; on flash: $(sha256sum /userdata/vibewand/unified/libqthook.so | cut -c1-16)"
grep -q "pen server listening on 127.0.0.1:18791" "$b/libqthook.so" || { echo "the staged library is not the hook"; exit 1; }
