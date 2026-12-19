# The pen as a hotspot (热点)

On 2026-12-16 the owner asked whether the pen can make a Wi‑Fi of its own, for
other devices to join and read what is on it: the recordings, the memos. This
file holds what was read on the pen, what was built before the first real
test, and what the real pen said that evening (§4), and how the hotspot went
on the pen's flash (§4.6). The design decision on how the hotspot is opened is
the owner's (§5).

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
(`SHARE_IDLE`, 900), and a watcher in RAM calls `ap-off` once two looks five
seconds apart find no server.

## 4. What the real pen said (2026-12-16, 18:29 to 21:14)

Everything ran from RAM, nothing on flash, with the pen on the cable:
`WORK=/tmp/pen-batch/hotspot-1/work KEYFILE=/tmp/pen-batch/hotspot-1/key sh
/tmp/pen-batch/hotspot-1/hotspot_once.sh ap-on`.

**Verified.**

- `ap-on`: `iw dev wlan0 info` says `type AP`, the log says `AP-ENABLED`, the
  pen holds `10.201.126.1`, and dnsmasq hands out addresses (a Mac got
  `10.201.126.63`, the owner's phone `10.201.126.131`).
- A Mac on the hotspot: the page (200, 7762 B), the list, a download whose
  sha1 is the pen's, the 404 for an address with another token, a second
  connection held open beside a request.
- After the two fixes below, with the watch on and the fork load of the
  recorders beside: forty seconds of wrong addresses with lists between (32
  of each, all answered), the server the same process from start to end, and
  of the watch's 27 looks none that found no server while 30 saw a request in
  flight.
- `ap-off` the way the page calls it: hostapd, dnsmasq and the share server
  end, and what had the pen on Wi‑Fi starts again as it ran. At 21:13 the pen
  was back on `test1` with `192.168.118.137`.
- From a Mac, with the watch on and forty seconds of wrong addresses: the
  hotspot stayed (above). Opened from a pen that was on a Wi‑Fi too: fifteen
  minutes the next morning with nobody touching the pen (§4.3).

**Not verified.** The owner's phone on the page after the second fix (two
tries before it failed, §4.2); what took the interface at 21:19 on
2026-12-16 (§4.3); the page by hand after `apply` (传到手机, the three lines,
关闭热点); AP and station on one radio; how long a recording takes to a
phone.

### 4.1 No device could join: two beacons

With hostapd's defaults the hotspot opened and no device stayed: a Mac left
with reason 17 (the information elements of message 3 differ from the beacon),
a phone dropped after the password. `hostapd -dd` showed why: it hands the
driver a second, different beacon once its WPA state machine is up (RSN
capabilities, then a WMM element), the driver of this pen keeps the first, and
message 3 carries the second. With `ieee80211w=0` and `wmm_enabled=0` the two
are the same and a Mac joined at 18:29 (`e767f5b`). The owner's phone needs
three tries to associate; then it holds an address.

### 4.2 The hotspot went as a phone asked for a page

Twice the owner joined, asked for the page, and the Wi‑Fi was gone a second
later; from the Mac the same at 20:28. The share server had not crashed: its
children were ended one by one, 19 ms apart, in the order of `pidof`, and then
the parent with status 0, the end of a termination signal it handles. That is
the recorder's `share_off`, run by our own watcher: a look had found no
server while one was serving a request.

The pen's `pidof` names every process it finds on one line, a space between;
`daemons` read that line with `read -r p`, as one pid. With a request in
flight the share server has a child of its own name, so the line held two
numbers, `[ -r "/proc/<a> <b>/cmdline"]` was false, and the watcher, whose
only source was `pidof`, saw nothing and called `ap-off`. A page is served in
milliseconds, so a look every five seconds rarely lands in one; an address
with another token sleeps a second before its 404 (`WRONG_TOKEN_MS`), and the
owner's phone asked for an old address both times. The first test at 18:29
asked for the right address only and lived its fifteen minutes.

Now `daemons` takes every word as a pid, the watcher looks at the recorder's
pid file as well, and it takes two looks in a row without a server before
`ap-off`. `tests/test_hotspot.py` holds it: its `pidof` prints the way the
pen's does, and a request being served no longer hides the server.

How it was found, for the next time: a wrapper named `sharehttpd` that ignores
the hang-up, writes every other signal it gets and the server's exit status;
the same request from the Mac as from the phone, one kind at a time, with a
look at the server after each; a logger of every process whose command line
names a helper or an end (`grep -l -f pats /proc/[0-9]*/cmdline`, one fork a
look, five a second), which showed the watcher's own children in the second
of the death and nothing else. What misleads: the server alone on the loopback
address answers every kind of request and lives, because no watcher looks at
it; a logger that greps ten patterns into each of 170 processes looks once in
two seconds and sees nothing short-lived.

### 4.3 The interface was taken back once (21:19), and the stock app did not do it on its own again

At 21:14 the hotspot was opened from a pen that was on `test1`; at 21:19:28,
281 seconds later, `ifconfig wlan0 down` ran (kernel log: `Comm: ifconfig`,
pid 9090, `WLAN OFF DONE`, `wifi shut off power`, a warning in
`cfg80211_netdev_notifier_call`), twice more the chip was power-cycled
(21:20, 21:27:08), and at 21:27 `wpa_supplicant -B -i wlan0 -c
/data/cfg/wpa_supplicant.conf -d` and `dhcpcd wlan0 -AL -t 0` ran again, from
the stock app's session (dhcpcd's session was 155, the app's; its output is in
the app's own log). hostapd lived until the interface came back and then left
(`Failed to set beacon parameters`, `AP-DISABLED`), dnsmasq left with its
address, and the share server went on serving an address the pen no longer
had.

The stock app has what it takes to do that: `WifiManager::reStartNet()` over
Rockchip's `RK_wifi_restart_network`, `RK_wifi_reset`, `RK_wifi_connect`, and
a `WifiPortal` that asks every two seconds whether the Internet is there.
That it does so on its own is not shown. The next morning (2026-12-17, 11:15
to 11:31) the same was done with recorders beside: the pen on `test1`, the
hotspot opened, a logger of every process that names ifconfig, wpa_supplicant
or dhcpcd with its parent and its session, and the app's Wi‑Fi lines followed
before its log turns over. In fourteen minutes and a half the app logged one
scan a minute (`RK_wifi_scan failed, error code=-2`) and nothing else, wlan0
was not touched, and the hotspot was closed by hand with the pen back on
`test1`. The evening before, every hotspot opened from a pen on no Wi‑Fi had
lived as long as it was left (up to twelve minutes).

What points at a hand: the app's sleep note says the screen was due off at
uptime 10545 (21:20:35), where for the hour before it said 5860. With the
screen going dark two minutes after the last touch, the pen was used at about
21:18:37, fifty seconds before the interface went down; a tap on a network in
the stock app's own Wi‑Fi page begins with taking wlan0 down. Whether somebody
was on that page is for the owner to say.

The watch now looks for hostapd too and, after two looks without it, does
what `ap-off` does: the share server of the hotspot is stopped even then,
the interface is flushed, and what had the pen on Wi‑Fi starts again. It does
not stop the stock app's Wi‑Fi page: a connect from that page, by hand, ends
the hotspot. A guard (the hook answering the `RK_wifi_*` calls that reset the
interface while the hotspot is on) is not built, and is the owner's call.

### 4.4 What the cable does, for anyone who debugs from adb

The shell of an `adb shell` command ends with SIGHUP to its process group. A
daemon started from that shell survives only with the signal ignored, which
is what the helpers do (`trap '' HUP` before the `exec`). A shell script put
around a daemon is not enough unless the script ignores the signal itself:
a wrapper that only inherited the ignore, or that trapped the signal to log
it, died with its server at the end of the command (20:10, 20:14). A Mac may
also not see the hotspot at once (`Could not find network` for up to forty
seconds after `AP-ENABLED`): ask again.

### 4.5 What is left to do on the pen

1. The owner's phone joins `TR205-xxxx` with the password and opens the
   address of the moment: play, download, delete, and the time one recording
   takes. `ap-state` then says `stations: 1`. The phone will say the Wi‑Fi has
   no Internet: the page is on the pen, so it stays.
2. The page by hand after `apply`: a picture of the three lines, and a person
   tapping 传到手机 and 关闭热点. `plan` comes before `apply` on a pen another
   session filled.
3. Whether the pen can stay on a Wi‑Fi while it is a hotspot (AP and station
   on one radio) is not tried: the helper does not attempt it.
4. What a failure would say: `"error":"hostapd"` with a `log` of `Could not
   configure driver mode` means this driver or firmware does not run AP mode
   from hostapd; the next thing to try is wpa_supplicant's own AP mode (P2P-GO,
   which `iw list` also names). `Could not set channel` is the channel: try 6
   or 11. `no_server` is the share server, not the hotspot.

If `ap-off` does not bring the pen back, by hand over adb, the words of the
boot script: `kill $(pidof hostapd) $(pidof dnsmasq)`, `ip addr flush dev
wlan0`, `ip link set wlan0 down && ip link set wlan0 up`,
`/usr/sbin/wpa_supplicant -B -D nl80211 -i wlan0 -c /userdata/cfg/wpa_supplicant.conf`
(`/data/cfg/` is the same file: `/data` is a link to `/userdata`), then
`dhcpcd wlan0`. The last resort is a restart of the pen: nothing of a running
hotspot is on flash (the helper and the key are, since §4.6), and the boot
script starts the Wi‑Fi as at every start.

### 4.6 On the pen's flash (2026-12-20)

The branch met the trunk of 2026-12-19 on `poteto/hotspot-merge` (another
session held the hotspot's worktree): the dispatcher is the trunk's plus the
`ap-*` case, which stands before `cards-*` because the one-line cases are kept
in alphabetical order; the recorder page carries the hotspot's panel over
`beginByKey`; the batches that hold the dispatcher are refilled. The suite on
that tree: 1790 passed, 0 failed (23:44:58 to 00:00:01). The run before said
one thing, that the case had stood after `lib-*`.

Before the merge the helper ran from RAM once more (23:19): `ap-on` in two
seconds; the pen asking its own hotspot address for the page and the list; a
Mac on the hotspot in nine seconds with the same page, the list and a memo
whose sha1 is the pen's; a wrong address 404; `ap-off`, the pen back on its
Wi‑Fi in one second. Two runs before that were the test's fault, and the
helper ended both as designed: one `ap-on` without `UNIFIED=` named found no
recorder helper beside the three staged files (`no_server`, after hostapd had
said `AP-ENABLED`; the pen back on its Wi‑Fi in the same second); one was
closed by a script that read JSON `true` as `False`. A Mac whose default route
is on its Wi‑Fi (so on 2026-12-19; on 2026-12-16 it was on a cable) is off the
Internet from the join to `ap-off`: twenty seconds here, with a detached
watchdog that would have put it back at 270 s.

`hotspot-1` went on the pen at 00:04:00 from the trunk 451b7f8 (three files,
verified; backups on the pen and on the Mac; `rollback hotspot-1` turns a
hotspot off first). Through the hook afterwards, the way the page asks:
`ap-state` off; `ap-on`, the page (200) and the list on `10.201.126.1`, a
download equal to the file on flash, 404 on a wrong address; `ap-off`, the pen
back on its address after one second. The first `ap-on` made
`/userdata/vibewand/hotspot.key` (20 bytes, mode 600).

Still not done by a person: §4.5, steps 1 and 2. The evidence:
`docs/evidence/2026-12-20T0004-hotspot-1-on-the-pen.txt`.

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
