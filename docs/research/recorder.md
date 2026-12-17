# The recorder (录音笔) on the pen

On the night of 2026-12-14 the owner asked for a worktree and three things,
in this order:

1. Record on the pen itself. With the USB cable plugged in, a local web
   service can download the recordings that are on the pen.
2. The phone. The phone opens a hotspot, the pen joins it, and the phone
   operates the download.
3. Bluetooth, if it can carry the recordings. This one is an evaluation, not
   a build: is Bluetooth fast enough?

This file is the contract the three pieces are built against, the numbers
behind it, and the Bluetooth answer (§6). `brief.md` §10 states the four
requirements and their done checks.

## 1. What the pen offers (read on the real pen, 2026-12-14 21:45 to 22:25)

| Question | Answer |
| --- | --- |
| Is there a network over the USB cable? | No. The gadget is configfs `rockchip`, configuration `adb_mtp` (`mtp.gs0` and `ffs.adb`). The kernel has none of `ecm`, `ncm`, `rndis`, `eem`: each `mkdir` under `functions/` fails, and `rndis.gs0` is missing although `/etc/init.d/S50usbdevice` creates it at boot. `adb reverse` is refused. **The cable carries adb and nothing else.** |
| How fast is adb, then? | One transfer over about 50 KB wedges adbd (known). Many small ones do not: 32 KB cut out with `dd` into `/tmp` and `adb pull`ed one at a time ran at **614 to 632 KB/s, 51 ms a chunk**, at 1 MB, 4 MB and 16 MB on 2026-12-14 22:10 to 22:15, every sha256 equal to the pen's, adbd alive afterwards. |
| Can the pen make small audio files? | Yes. `lame 3.100` and `sox 14.4.2` are on the pen. `arecord -t raw` piped into `lame -r -s 16 -m m -b 32 -S -t -` made 6.08 s of speech into 24,336 bytes (MPEG-2 Layer III, 16 kHz mono, 32 kbps CBR, about 4 KB a second); `afinfo` and `ffprobe` on the Mac read it. MP3 plays in iOS Safari, Android Chrome and on the computers with nothing added. |
| Is there a web server on the pen? | No. BusyBox 1.27.2 has `inetd`, `tftp`, `wget` and no `httpd` or `nc`. Port 80 is free (the pen listens on 22, 5037 and 18791). |
| Room | `/userdata` (ext2) had 504 MB free, 288 MB of RAM free, `/tmp` is a 488 MB tmpfs. An hour of MP3 is 14.4 MB. |
| Sound | `arecord -D default -f S16_LE -r 16000 -c 1` records while the stock app runs (measured 2026-12-14 afternoon and again tonight). |

Two consequences shape the design. The same web page and the same small API
serve the phone and the computer, and only the transport differs: the pen
answers over Wi‑Fi, a bridge on the computer answers over adb. And recordings
are MP3, because on every road here bytes are the slow part.

## 2. Where things live

| On the pen | What |
| --- | --- |
| `$U` = `/userdata/vibewand/unified` | `recorder_once.sh` (the helper), `RecorderPage.qml`, `sharehttpd` (the server), `share-index.html` (the page) |
| `/mnt/sdcard/vibewand/recordings/` | `index.tsv` and one `<id>.mp3` a recording, since batch `storage-1` (below); `/userdata/vibewand/recordings` is a link to it |
| `$W` = `/tmp/vibewand-pen-cmd` (RAM) | `rec.pid`, `rec.id`, `rec.start`, `rec.json`, `share.pid`, `share.json`, and the hook's `<verb>.in` bodies |

**Room, read on the pen on 2026-12-17 at 20:03.** The 8 GB eMMC is cut into
fixed partitions. The recorder's page had said “剩余 485.7 MB, 约还能录 2070
分钟”, and the owner asked why, “不是还有 2GB 吗”: `/userdata`, where the
recordings were, is a 504 MB partition, and that number was nearly all of it.

| Partition | Size | Free | What is on it |
| --- | --- | --- | --- |
| `/mnt/sdcard` (`mmcblk1p12`, ext2, in `/etc/fstab`) | 2.87 GiB | 2.87 GiB | the stock app's empty `export/`, `log/`, `tempUser/`; our `vibewand/recordings` and `vibewand/music` since `storage-1` |
| `/audiodata` | 1.48 GiB | 210 MB | the stock offline voices |
| `/aidata` | 1.01 GiB | 448 MB | the stock dictionaries |
| `/userdata` | 504 MB | 485 MB | everything else of pen-hub: `vibewand/`, the batches' backups, the stock app's databases and logs |

The other 1.4 GB are `rootfs`, `oem`, `boot`, `recovery` and the small
partitions. What was read about `/mnt/sdcard` before using it: `/sdcard` is a
link to it and the stock app reads `/sdcard/albums/`; `sg_system.sh` makes
`log/` and `export/` there; the USB mass-storage mode is another thing, an
image file `/userdata/ums_shared.img`; MTP is on (`adb_mtp`, `mtp-server`
running) and its binary names `Sogou-sdcard` and `/../sdcard`, so a computer
on the cable probably shows this partition — not tried. The stock app's
factory reset “抹掉所有的本地数据” is C++ and was not read: whether it
formats `/mnt/sdcard` is unknown.

The owner's word, 2026-12-17 at 20:47: “肯定要挪啊，音乐和录音都应该用那
2GB”. So `REC_DIR` and `LIB_DIR` default under `/mnt/sdcard/vibewand/`, and
batch `storage-1` copies what is there file for file (each file's sha256
compared before the old copy goes), leaves the old names as links, and is
applied again untouched when they are links already. A recording that runs,
a song that plays or the share server defers the move: the files are in place
and the batch says so on its last line. A boot that did not mount the
partition leaves the path a folder of the root filesystem (227 MB free,
nothing seen again once it is mounted), so the recorder and the memo helper
answer `no_disk` when `df` names `/dev/root`.

`index.tsv` has one line per recording, five fields separated by one tab, no
header, oldest first. Every field is ASCII with no tab and no new line:

```
<id>\t<file>\t<start>\t<dur>\t<bytes>
20261214T221053\t20261214T221053.mp3\t1797257453\t366\t1468800
```

`id` is the start time as `YYYYMMDDTHHMMSS` on the pen's clock, `file` is the
name inside the recordings directory, `start` the epoch second the recording
began, `dur` the seconds of audio, `bytes` the size of the file. Both servers
read this file on every request, so nothing is cached. A line with the wrong
number of fields is skipped. An `.mp3` with no line (the pen died while
recording) gets one the next time the helper lists: `start` is the file's
mtime and `dur` is `bytes * 8 / 32000`.

## 3. The helper: `recorder_once.sh <verb> [id]`

It follows the other helpers: busybox ash (POSIX, no `local`, no arrays, no
`$'...'`), `curl -4`, a whole answer on stdout as one line of JSON, and for
the tests on a Mac every tool and path comes from the environment with the
pen's value as the default: `ARECORD`, `LAME`, `WORK`, `REC_DIR`, `UNIFIED`.

| Verb | Body | Answers |
| --- | --- | --- |
| `rec-start` | | Starts `arecord -q -D default -f S16_LE -r 16000 -c 1 -t raw` piped into `lame -r -s 16 -m m -b 32 -S -t - <REC_DIR>/<id>.mp3` and answers a third of a second later: `{"ok":true,"id":"..","rec":true}`. `{"ok":false,"error":"recording"}` when one runs already; `low_space` when the recordings directory has under 20 MB free; `no_mic` when `arecord` could not have the microphone, because AI 聊天 or 语音速记 is recording: the pen has one. A watchdog stops the recording the same way when the space runs out. |
| `rec-stop` | | Stops it, waits for `lame` to finish, adds the line: `{"ok":true,"id":"..","dur":N,"bytes":N}`. `{"ok":false,"error":"not_recording"}` otherwise, except that a recording that ended by itself a moment before the tap is filed and answered as kept. |
| `rec-state` | | `{"ok":true,"rec":false,"sec":366,"count":3,"bytes":2906800,"free":504435712,"share":{"on":true,"url":"http://10.148.7.137/482913/"}}`. `sec` is how long the running recording has lasted, `count` and `bytes` the finished ones, `free` the free bytes of the recordings directory. `share` is `{"on":false}` when it is off, `{"on":false,"error":"no_wifi"}` when Wi‑Fi has no address. |
| `rec-list` | | `{"ok":true,"count":N,"total_bytes":N,"free":N,"recordings":[{"id":"..","t":1797257453,"dur":366,"bytes":1468800}]}`, newest first, at most 60 of them (the hook answers at most 8 KB); `count` is the whole number. |
| `rec-delete` | the id | Removes the file and the line. `{"ok":false,"error":"unknown_id"}` or `"recording"`. The id may also come as the second argument, which is how the bridge on the computer sends it. |
| `rec-share-on` | | Starts `sharehttpd` (§4) on the IPv4 address of `wlan0`, port 80, with a fresh token of eight digits out of `/dev/urandom` (not worked out from the clock and the pid), unless it runs there already with that address (then the same URL again). Answers `{"ok":true,"share":{"on":true,"url":"http://<ip>/<token>/"}}`; with no address `{"ok":false,"error":"no_wifi","share":{"on":false,"error":"no_wifi"}}`, with no server on the pen `"no_server"`. Wi‑Fi power save is switched off first. |
| `rec-share-off` | | Stops `sharehttpd`: `{"ok":true,"share":{"on":false}}`. |

The helper is idempotent: a `rec-stop` with nothing running, or `rec-share-on`
twice, leaves the pen in the state the second call asks for. Both ends of its
pipeline ignore the hangup: under adb the shell that ran `rec-start` is hung up
when its call ends, and on the real pen a plain background recording died with
it (2026-12-15 00:17). The hook's `popen` never hangs up, so this only shows
through adb, which is how the pre-flight and the bridge reach the helper.

A pid is the helper's only while `/proc/<pid>/cmdline` still names its own
`arecord`, its `lame` or its `sharehttpd`. A number comes round again once its
process is gone, and a stale `rec.pid` from a recording that died hours ago must
never make the helper wait on, or signal, somebody else's process. A recording
runs while its `arecord` does and until its `lame` has written the last frame:
before that the file is not whole.

`pen_cmd.sh` gets one line, in the alphabetical place of its prefix:
`rec-*) exec "$UNIFIED/recorder_once.sh" "$verb" ;;`.

## 4. The share API: one page, two servers

The page is `src/pen_hub/share/index.html`, one file, Simplified Chinese, no
resource from outside, every link relative. It works under any base path. On
the pen the base is `http://<ip>:<port>/<token>/`; on the computer it is
`http://127.0.0.1:8792/`. Both servers answer this table the same way, and
`tests/test_share_api.py` holds each of them to it.

| Request | Answer |
| --- | --- |
| `GET ` (the base) | the page, `text/html; charset=utf-8` |
| `GET api/ping` | `{"ok":true}` |
| `GET api/list` | `{"ok":true,"count":3,"total_bytes":2906800,"free":504435712,"recordings":[{"id":"..","file":"..mp3","t":1797257453,"dur":366,"bytes":1468800}]}`, newest first. `count` is the whole number; `recordings` is every line on the bridge and the newest 200 on the pen. `free` is a number, or `null` when the server cannot know. |
| `GET` or `HEAD api/file/<id>` | the MP3: `audio/mpeg`, `Accept-Ranges: bytes`, `Content-Length`. With `?dl=1` it also has `Content-Disposition: attachment; filename="<file>"`. An unknown id is `404` with `{"ok":false,"error":"unknown_id"}`. |
| the same, with a `Range` header | `206` with `Content-Range: bytes a-b/N` and exactly those bytes. `bytes=a-` runs to the end, `bytes=-n` is the last n bytes, an end past the file is cut at `N-1`. A start past the end is `416` with `Content-Range: bytes */N`. Several ranges, or a header that does not parse, are ignored and the whole file is sent with `200`. |
| `POST api/delete`, body `id=<id>` | what the helper's `rec-delete` answers. Anything else is `405` with a `Allow` header. |
| any other path | `404` with `{"ok":false,"error":"not_found"}` |

Every answer has `Cache-Control: no-store` and `Connection: close`. iOS Safari
asks for one byte first and then ranges, which is why ranges are part of the
contract and not a refinement.

### The pen's server: `sharehttpd`

```
sharehttpd <ipv4> <port> <token> <recordings-dir> <page.html> [idle-seconds]
```

One static aarch64 program built the way `libqthook.so` is (Apple clang
`--target=aarch64-linux-gnu -nostdinc -DPT_PEN -ffreestanding`, rust-lld
`-static -e _start`, its own syscalls and entry point), by
`pen-unified/share_build.sh` into `pen-unified/sharehttpd`, under 49 KB for the
cable. The same source builds on the Mac with `cc -DPT_HOST -O2 -Wall -Wextra`
for the tests.

- It binds the one address it is given and nothing else, and serves only
  under `/<token>/`. Any other path is `404` after a one second pause.
- It takes one connection at a time in the parent and gives each one a child
  (`fork`), so a browser's idle second connection holds nobody up. A child
  answers one request and exits.
- It exits with 0 when no connection has arrived and no child is alive for
  `idle-seconds` (900 by default), and on SIGTERM. Exit 2 on a wrong command
  line, 1 when it cannot bind.
- It serves twelve connections at once, the most a browser opens and a few
  more; the thirteenth is closed without an answer, so a token cannot be
  guessed many at a time. A child that has ended frees its place at once.
- A transfer that nobody takes a byte of for thirty seconds is given up: a
  phone that falls asleep mid-file holds no place until the network gives up
  on it a quarter of an hour later. The file goes over a socket made
  non-blocking for the transfer, so a write never waits. Measured on the Mac
  build with the wait built at two seconds: the child gave up, a ping was
  answered meanwhile, and the server then left by its idle rule.
- It writes nothing, to a log or elsewhere, except when a phone deletes a
  recording: then the table is replaced whole, through a temporary name and a
  rename. A file is read from the recordings directory by the name in
  `index.tsv`, never by a name from the URL.
- It knows the recording that runs the way the helper leaves it, in the `WORK`
  directory (`/tmp/vibewand-pen-cmd` unless the environment says otherwise):
  `rec.id` names it, and it is running while `rec.pid` is not there yet or names
  a live pid. Such a recording is refused with `{"ok":false,"error":"recording"}`.

### The computer's bridge: `python -m pen_hub.recorder_usb`

The hub's own HTTP door (`pen_hub.http`) on `127.0.0.1:8792` only (`uv run python
-m pen_hub.recorder_usb`, `--port` to move it). It finds the pen through the adb
server (`adb` from `ADB` or `~/android-sdk/platform-tools`, the serial from
`SERIAL` or the one pen), and reaches the recordings the only way the cable
allows: a file is read in 32 KB pieces, each cut out with `dd` on the pen and
pulled in its own adb call, so no one transfer comes near the size that wedges
adbd. A response streams: the browser receives a piece as soon as it has
arrived. `api/delete` runs `recorder_once.sh rec-delete <id>` over adb. When the
pen is not on adb, `api/list` answers `503` with `{"ok":false,"error":"no_pen"}`,
and with no helper on it `503` with `"no_recorder"`; the page says so. Before
a list it calls the helper's `rec-state` once, because that call files a
recording that ended without a stop (the pen died while recording). It answers
only a request whose `Host` is `127.0.0.1` or `localhost`, with any port: a name
made to resolve to the loopback address gets `403` and nothing. The pen's two
paths come from `PEN_HUB_PEN_RECORDINGS` and `PEN_HUB_PEN_HELPER` when a
pre-flight runs them from RAM.

**One microphone.** While the recorder records, AI 聊天 and 语音速记 cannot hear:
their `arecord` cannot open the device. The other way round is closed: those
pages used to stop every `arecord` on the pen with `killall`, which ended a
recording without a word; `voice_once.sh` now stops only the recording it
started itself. When a recording ends by itself, the page says 录音停了，已经存下.

**The pill.** 录音 sits inside the 查词典 tile's area on the castle home. In QML
a later sibling takes the tap first, so the pill is lifted with `z: 1`; it stays
declared before the tiles so the branch with the music pill merges cleanly.

## 5. Who owns what

| Owner | Files |
| --- | --- |
| The recorder on the pen | `pen-unified/recorder_once.sh`, `RecorderPage.qml`, the `rec-*` line of `pen_cmd.sh`, the 录音 card of `CastleHome.qml`, `tests/test_recorder.py` |
| The page and the bridge | `src/pen_hub/share/index.html`, `src/pen_hub/recorder_usb.py`, `tests/test_recorder_usb.py`, `tests/test_share_api.py` |
| The pen's server | `pen-unified/share_httpd.c`, `share_build.sh`, `sharehttpd`, `tests/test_share_httpd.py` |
| The integrator, after the three merge | `pen-batches/unified-1/` (`make.sh`, `manifest`, `check.sh`), the lists of `tests/test_unified.py`, `README.md`, `docs/verification.md` |

The page rules are those of the other pages (`tests/test_unified.py`): QtQuick
2.9 with JavaScript 5, the look of `ChatPage.qml`, it talks to the pen through
`http://127.0.0.1:18791/` and returns with `PenSettings.pageStack.pop()`. The
录音 entry is the first card of the home's second page (the `cards` table of
`CastleHome.qml`: 98×64 at (8, 34), a red disc, the label 20 px). It took the
place of a 34×15 pill in the top strip, which the owner rejected on 2026-12-15
(“不要搞一个小按钮，点也点不到”); the page is turned by a drag or by the pager
at the top, and the sizes a child can tap are `AGENTS.md`, Product rules.

## 6. Bluetooth: can it carry the recordings?

**Not for the iPhone, at any speed. On Android it could, through an app that
does not exist, at a quarter of what the hotspot does. Recommendation: leave
Bluetooth out.**

What the pen has (read on the real pen, 2026-12-14 22:00):

| Fact | Value |
| --- | --- |
| Controller | Broadcom (manufacturer 15), firmware `BCM4343A1.hcd`, on an HCI UART (`/dev/ttyS1`) |
| HCI and LMP version | 0x8, subversion 0x2209 |
| Mode | BR/EDR only. `hciconfig -a` says `Type: BR/EDR`; `hcitool cmd 0x03 0x0003` for feature page 1 and page 4 answers status 0x12 (invalid parameters), so the controller has page 0 only and shows no LE features. |
| Features (page 0) | `bf fe cf fe db ff 7b 87`: 2 Mbps and 3 Mbps modulation (EDR), 5-slot EDR ACL, secure simple pairing, the secure connections bit. ACL MTU 1021:8. |
| UART speed | `stty -F /dev/ttyS1`: **1,500,000 baud** |
| State | `UP RUNNING PSCAN ISCAN`, name `VibeCodingWand-TR205`, set by the upstream `bt_sp_init.sh`. `rfkill` shows nothing blocked. |
| Host stack | BlueZ 4.101 `bluetoothd`; `hciconfig`, `hcitool`, `hciattach` are installed, `bt-agent`, `bluetoothctl`, `obexd` and `obexctl` are not. The pen has no pairing agent today (upstream's daemon retries `bt-agent` every 3 s). `vibewandd` serves an RFCOMM SPP channel 1. |

**The speed.** The UART is the ceiling and it is a hard one: 1,500,000 baud is
187.5 KB/s before HCI and RFCOMM framing. An SPP link on EDR usually reaches
60 to 70 percent of the HCI ceiling, so **100 to 140 KB/s** is the most to
expect. That is inferred from the bound, not measured: a measurement needs a
second Bluetooth device paired with the pen, and pairing needs an agent the
pen does not have. For a recording it means:

| An hour of | Size | Over Bluetooth (inferred) | Over the hotspot (see below) |
| --- | --- | --- | --- |
| MP3, 32 kbps (what the recorder makes) | 14.4 MB | 100 to 140 s, about 30 times faster than real time | a few seconds |
| WAV, 16 kHz mono | 115 MB | 14 to 19 minutes, 3 to 5 times real time | about 4 minutes |

**The phones.**

| Phone | Classic Bluetooth with the pen |
| --- | --- |
| iPhone | Impossible. iOS gives third-party devices only BLE (Core Bluetooth) and the standard audio and network profiles; there is no SPP, no OPP, and no file transfer over classic Bluetooth for an app. This controller has no BLE. |
| Android, no app | Only OPP: the pen could push a file into the phone's Bluetooth inbox, after pairing. Nothing lets the phone pull. |
| Android, with an app | SPP works. The app, the pairing agent on the pen and a protocol are all to be written. |
| A browser on either | Web Bluetooth is BLE only, and iOS has none of it. |

**Against the hotspot.** Wi‑Fi needs no pairing, no app and no agent, works on
both phones, and does not depend on what the controller has. The pen moved
520 KB/s to the Mac over tftp on the home Wi‑Fi on 2026-12-13; HTTP over the
hotspot is to be measured with the phone (§7). Bluetooth would save the step
of opening the hotspot, and on this hardware it would cost a slower transfer
for every recording.

If Bluetooth is ever wanted after all, the path is Android with an installed
app: first a pairing agent on the pen and a real SPP measurement against the
bound above, then the protocol.

## 7. What only the real pen can tell

Nothing of this ran on the pen's flash yet. In this order:

1. `tools/pen_batch.sh check unified-1`: the helper's syntax, the ELF header
   of `sharehttpd`, and the server started from RAM on `127.0.0.1`, asked by
   `curl -4` on the pen.
2. Ten seconds recorded through the helper from RAM, pulled in pieces, read
   by `afinfo` on the Mac.
3. The batch applied and the stock app restarted; the 录音 card opens the
   page; a recording made by touch; a photograph of the page (there is no
   framebuffer screenshot).
4. `rec-share-on` on the hotspot `10.148.7.137`, `curl -4` from the pen
   itself, then the owner's phone on the URL the page shows: play, download,
   delete, and the time one recording takes.
5. The bridge on the cable: the same recording downloaded, its sha256 equal
   to the pen's.
