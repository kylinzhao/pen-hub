rm -f /userdata/vibewand/Main.qmlc
rm -f /userdata/vibewand/assets/castle-bg.png \
      /userdata/vibewand/assets/thinking-bg.png \
      /userdata/vibewand/assets/stars-1.png \
      /userdata/vibewand/assets/stars-2.png \
      /userdata/vibewand/assets/stars-3.png \
      /userdata/vibewand/assets/owl-up.png \
      /userdata/vibewand/assets/owl-dn.png \
      /userdata/vibewand/assets/wifi.png
rmdir /userdata/vibewand/assets 2>/dev/null || true
sync
