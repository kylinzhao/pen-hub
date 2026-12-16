# The pen as a hotspot (热点)

On 2026-12-16 the owner asked whether the pen can make a Wi‑Fi of its own, for
other devices to join and read what is on it: the recordings, the memos. This
file holds what was read on the pen, what was built before the first real
test, and what only the real pen can tell (§4). The design decision on how the
hotspot is opened is the owner's (§5).

## 1. What the pen offers (read on the real pen, 2026-12-16, 15:57 to 16:10, read-only)

| Question | Answer |
| --- | --- |
| Which radio, which driver | Broadcom DHD ("wl") 1.363.125.15, built into the 4.4.189 kernel (`cywdhd.ko`, loaded by `/etc/init.d/S66load_wifi_modules`), with the firmware `7.46.58.28 (r717266 CY)` from `/system/etc/firmware/fw_cyw43438.bin`. |
| Does the driver say it can be an AP | `iw list` names managed, IBSS, **AP**, P2P-client, P2P-GO and P2P-device. That is the driver's claim. **AP mode has never run on this pen.** |
| The programs | `hostapd` 2.6 with nl80211 (and `hostapd_cli`), `dnsmasq` 2.78, `wpa_supplicant` 2.6, `wpa_cli`, `iw`, `iwconfig`, `iptables`, `start-stop-daemon`, `killall`, `pidof`. BusyBox 1.27.2 has `udhcpc` and `dnsd`, and neither `udhcpd` nor `httpd`. `ip` is BusyBox's: `addr add`, `del`, `show`, `flush`, `route`, `link set`. |
| What shipped for it | `/etc/hostapd.conf`: `wlan0`, ssid `test`, channel 1, no password. `/etc/dnsmasq.conf` (and a copy in `/userdata/bin/`): the pen at `10.201.126.1`, addresses `10.201.126.50` to `150`. Both are buildroot's default files: only `/etc/init.d/S80dnsmasq` refers to them, no script starts hostapd, and no dnsmasq was running at 15:57. |
| How the pen joins a Wi‑Fi | `/userdata/system/dicpen`, lines 50 to 92: one `wpa_supplicant` (nl80211) and then `udhcpc -i wlan0 -b -q` or `dhcpcd wlan0`, once at boot, with retries. There is no watchdog that starts them again. At 15:57 the pen ran `wpa_supplicant -B -i wlan0 -c /data/cfg/wpa_supplicant.conf -d` and `dhcpcd wlan0 -AL -t 0` on the SSID `test1` at `192.168.118.137`: not the words of the boot script, so something else had started them. The helper therefore writes down what runs, instead of repeating a script (§2). |
| What there is to read | The recordings in `/userdata/vibewand/recordings/` with their `index.tsv`, and since the trunk's `007dd6c` the voice memos the pen keeps (`/userdata/vibewand/memos`, `memo_once.sh`), filed in the same table. `sharehttpd` with `share-index.html` in `/userdata/vibewand/unified/` serves both. At 15:57 the pen held two recordings and no memo. |
| `ps` | Without `-e` it shows only the adb shell's own processes. `ps -e` shows the pen's. |

## 2. What was built before the test (branch `poteto/hotspot`)

`pen-unified/hotspot_once.sh`, called by the page through `pen_cmd.sh` as
`ap-on`, `ap-off`, `ap-state`:

| Verb | What it does | Answers |
| --- | --- | --- |
| `ap-on` | Writes down the programs that have the pen on Wi‑Fi, as they ran (from `/proc`), and stops them. Starts `hostapd` with a configuration in RAM: WPA2 with a password, channel 1. Gives `wlan0` the address `10.201.126.1` and starts `dnsmasq` to hand out `10.201.126.50` to `150`. Asks the recorder's helper (`rec-share-on`) for the share server, which then serves on the hotspot's address. | `{"ok":true,"ap":{"on":true,"ssid":"TR205-6031","pass":"…8 digits…","url":"http://10.201.126.1/<token>/","stations":0}}` |
| `ap-off` | Stops the share server and the hotspot, and starts again what it wrote down. Waits up to 15 s for an address. Two calls at once (a tap and the watcher of §3) do the work once. | `{"ok":true,"ap":{"on":false},"wifi":{"on":true}}` |
| `ap-state` | Reads only. `stations` is the number of devices that hold an address. | The `ap` object of `ap-on`, and `wifi`. |

- **Everything is in RAM**, under `WORK` (`/tmp/vibewand-pen-cmd`): the
  configurations, the log, the note of what to start again. A pen that restarts
  is as it was. One file is kept, `/userdata/vibewand/hotspot.key`: the name
  and the password, made the first time out of `/dev/urandom`, so that a phone
  which joined once joins again on its own. The name ends in the last two bytes
  of the pen's address (`TR205-6031` for `20:4e:f6:94:60:31`).
- **A start that fails anywhere leaves the pen as it was.** What is missing is
  said before anything is stopped (`no_tool`, `no_key`); a hostapd that cannot
  make a hotspot, a dnsmasq that does not start or a missing share server
  takes everything down again and starts the pen's Wi‑Fi once more. The
  answers carry the last line hostapd wrote (`log`), which is what tells a
  driver that refuses AP mode from anything else.
- **Only our own processes are stopped.** A pid counts when its command line
  names the program and, for hostapd and dnsmasq, carries our configuration
  file: a dnsmasq of somebody else's is left alone.
- **The page.** On `RecorderPage.qml`, 传到手机 asks for `ap-on` where the pen
  has no Wi‑Fi (where the page used to say "先让它连上手机的热点"), and for the
  share server on the pen's Wi‑Fi everywhere else, with the QR panel of the
  trunk (`share-qr-1`) on top of it. With the hotspot on there is no QR panel:
  the page shows the hotspot's name, its password and the address, in three
  lines of 14 px, and the button says 关闭热点.
- **The tests**, `tests/test_hotspot.py`: the helper under `sh` on the Mac with
  every tool a stub (hostapd and dnsmasq are sleeps that write their command
  line the way a process shows it in `/proc`), the recorder's helper for real
  between them, and the page and the batch read as text.

The batch is `pen-batches/hotspot-1`: the helper, the dispatcher and the page.
Its pre-flight (`tools/pen_batch.sh check hotspot-1`) runs in the pen's RAM and
never opens the hotspot: `ap-state` from RAM answers `on: false`, the
dispatcher line is checked, and that hostapd and dnsmasq are on the pen. The
dispatcher and the page carry every line merged into the trunk when the batch
was filled, so `plan` comes before `apply` on a pen another session filled.

## 3. What the pen gives up while it is a hotspot

The pen has one radio. While the hotspot is on, the pen is not on the home
Wi‑Fi: no hub, so no Hermes, no 问百科, no 对话翻译, no memo filed, and the cloud
voice is out of reach (the GLM and the plan are reached over the Internet).
`ap-off` starts the pen's Wi‑Fi again. Whether the radio can be on a Wi‑Fi and
a hotspot at once is not known (§4, step 6).

The hotspot ends by itself: the share server stops after fifteen quiet minutes
(`SHARE_IDLE`, 900), and a watcher in RAM calls `ap-off` when it is gone.

## 4. What only the real pen can tell

Nothing of this has run on the pen. In this order, with the pen on its home
Wi‑Fi and USB adb as the way back (adb does not depend on the pen's Wi‑Fi):

1. `tools/pen_batch.sh plan hotspot-1`, then `check hotspot-1`: the syntax of
   the helper, the dispatcher line, `ap-state` from RAM, all without a write.
2. The helper from RAM, nothing on flash: `WORK=/tmp/pen-batch/hotspot-1/work
   KEYFILE=/tmp/pen-batch/hotspot-1/key sh /tmp/pen-batch/hotspot-1/hotspot_once.sh
   ap-on`, and its one line of JSON. Then `iw dev wlan0 info` (the type must be
   `AP`), `cat $WORK/ap-hostapd.log` (the line `AP-ENABLED`), `ip -4 addr show
   wlan0` (`10.201.126.1`), `pidof dnsmasq`.
3. The owner's phone joins `TR205-xxxx` with the password and opens the
   address in its browser: play, download, delete, and the time one recording
   takes. `ap-state` then says `stations: 1`. The phone will say the Wi‑Fi has
   no Internet: the page is on the pen, so it stays.
4. `ap-off`: the pen is on `test1` again with an address, `pidof wpa_supplicant`
   names one, `rec-state` says `no_wifi` nowhere. Then the page by hand after
   `apply`: a picture of the three lines, and a person tapping 传到手机 and
   关闭热点.
5. What a failure would say: `"error":"hostapd"` with a `log` of `Could not
   configure driver mode` means this driver or firmware does not run AP mode
   from hostapd; the next thing to try is wpa_supplicant's own AP mode (P2P-GO,
   which `iw list` also names). `Could not set channel` is the channel: try 6
   or 11. `no_server` is the share server, not the hotspot.
6. Whether the pen can stay on the home Wi‑Fi while it is a hotspot (AP and
   station on one radio) is not tried: the helper does not attempt it.

If `ap-off` does not bring the pen back, by hand over adb, the words of the
boot script: `kill $(pidof hostapd) $(pidof dnsmasq)`, `ip addr flush dev
wlan0`, `ip link set wlan0 down && ip link set wlan0 up`,
`/usr/sbin/wpa_supplicant -B -D nl80211 -i wlan0 -c /userdata/cfg/wpa_supplicant.conf`
(`/data/cfg/` is the same file: `/data` is a link to `/userdata`), then
`dhcpcd wlan0`. The last resort is a restart of the pen: nothing of the hotspot
is on flash, and the boot script starts the Wi‑Fi as at every start.

## 5. For the owner to decide

1. **When 传到手机 opens the hotspot.** As built: only where the pen has no
   Wi‑Fi. At home the recordings go over the home Wi‑Fi as before, and the pen
   stays online for AI 聊天 and the rest. The other way: always the pen's own
   hotspot, one flow everywhere and the phone never needs the pen's Wi‑Fi, at
   the price of the pen leaving the home network for every transfer (and of
   step 4 proving that it comes back every time). It is one line in
   `shareVerb()` of `RecorderPage.qml`.
2. **The requirement.** `brief.md` §10 RA3 says the phone opens a hotspot and
   the pen joins it. If the pen's own hotspot is the way, RA3 reads: the pen
   opens the hotspot, the phone joins it, the phone's browser opens the address
   the pen shows.
3. **Memos through the hotspot** need nothing more: the memos the pen keeps are
   filed in the recorder's table and served by the same share page, which
   labels them 语音速记. What the page does not do yet is a code the phone can
   scan to join the hotspot: the name and the password are typed (§2).
