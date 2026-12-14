# 城市之声 · 城市电台 (LEO Radio) — design for the Sogou TR205 pen

Research for re-implementing FoloToy play 65 (`ai-passport.folotoy.cn/plays/65/`,
author Leo) as a play of our castle on the TR205. Source code is not published;
everything below was read from the play's page text, its gallery image and a
frame-per-second pass over its 15 s video, then matched against what the pen can
do. Companion file: `radio-stations.json` (the verified directory).

## 1. Feature inventory (from the play's text and video)

Certain (read in description.zh / instructions.zh / changelog.zh, or seen in the video):

| # | Feature | Evidence |
| --- | --- | --- |
| F1 | Listening page: header `LEO RADIO` + clock + signal + battery; `CH 01 / 06` counter; station name (`中国之声`) + one tag line (`新闻综合 · 网络直播`); an FM dial ruler `88…108` with a pointer and a city label (`NATIONAL`, `GUANGZHOU`); bottom row `下一台 调定播放 长按设置` | video frames 1-3, 7-15 |
| F2 | An EQ-bar visualiser that pulses with the audio ("彩色粒子随声音起伏") | video frames 1, 9; changelog "星尘" style |
| F3 | Buffering state text `正在缓冲电台` before playback starts | video frame 7 |
| F4 | City menu: `城市电台 / 自动定位` + vertical city list (北京 上海 广州 深圳 长沙 杭州 成都 京津冀城市), highlighted row, footer `确定选择 长按返回` | video frame 5 |
| F5 | Per-city station list (`CH 01 / 05` for 广州Radio1) | video frames 7-15 |
| F6 | City roam 城市漫游: switch city every 5/10/30 min, random; keys double-press to hop immediately, OK to stay | changelog 1.9.6 |
| F7 | Pinyin-initial station search (输入拼音首字母，如广州 GZ) | instructions §3 |
| F8 | Network setup via captive portal hotspot (LEO Radio → 192.168.4.1) | instructions §1 |
| F9 | Clock page when idle, wakes on any key; particles flow slowly when idle ("闲置时变成一座有流动声纹的时钟") | instructions §2, description |
| F10 | Last 10 stations recently heard, replayable ("最近听过的十个电台") | description |
| F11 | Pause/resume (确定播放), volume (上下键), next/prev station (双击) | instructions §2 |

Inferred (visible or strongly implied, not spelled out): pause icon `⏸` + `正在播放` status line (frame 1 bottom); the dial pointer jumps per city group, i.e. each city has its own "band" of stations; favorites are kept by simply remembering recent plays (no explicit favorites UI seen); the dial is decorative (a web stream has no real frequency).

## 2. Fit on the pen (same / adapted / dropped)

| Play feature | On the pen | Why |
| --- | --- | --- |
| F1 listening page | Same layout, our art | 320x170 landscape is bigger than the FoloToy screen; same castle night palette (#080c24→#151b42, gold #ffe9ad, accent #ffd35e), starfield background. Dial ruler kept as the visual metaphor, one pointer per city. |
| F2 visualiser | Same, driven by `pentools scope` | FoloToy decodes audio in firmware; we tee the decoded PCM and analyse it. |
| F3 buffering text | Same (`正在缓冲电台`) | Same need. |
| F4 city menu | Same layout, touch scroll | Our page is touch-first; highlight row + taps replace up/down keys. |
| F5 station list | Same | — |
| F6 city roam | Same intervals (5/10/30), **touch instead of keys** | The pen has no up/down/OK keys for our pages (only power and Vol± handled by the stock C++ side). A `换一个` button replaces double-press hop; a `停止漫游` button replaces OK-to-stay. |
| F7 pinyin search | Adapted to a letter strip | The play's search targets dozens of cities; we ship 5 cities in v1. A horizontal `全国 B S G Z` jump strip keeps the same 拼音首字母 mechanic without an on-screen keyboard (touch keyboard at 320x170 would be a page of its own). |
| F8 captive-portal Wi-Fi setup | Dropped | The stock system settings already own Wi-Fi (the pen is on home Wi-Fi or a phone hotspot); no firmware to configure. |
| F9 idle clock | Same | Timer inside our page (allowed; the no-Timer rule is only for CastleHome). Radio keeps playing under the clock, as in the play. |
| F10 recent ten | Same | Persisted by shell, see §3.8. |
| F11 play/pause/volume | Same; volume via Vol± keys + on-page buttons | Vol± works globally through the stock app; on-page buttons call `devManager.setVolume` like the stock pages do. |

Background play — **decision: radio keeps playing when the user leaves the radio page.**
The pipeline is detached shell (`gst-launch`/`curl`), so the stock `MainView` calling
`ttsManager.stop()` on every depth change cannot touch it. ALSA playback goes through
plug→softvol→dmix, so radio, stock sounds and our speech mix; nothing else on the pen
opens an exclusive ALSA device. Two integrations follow from this decision:
(a) `voice-start` (hold-to-talk) stops the radio first — a mic recording over a playing
radio would ruin ASR, and the spoken answer needs a quiet speaker;
(b) re-entering the radio page re-binds the UI to the running pipeline instead of starting
a second one (radio-start is idempotent: same station + already playing → just re-render).

## 3. Design

### 3.1 Pages at 320x170

Listening page `RadioPage.qml` (the only page in v1 besides the picker):

```
┌────────────────────────────────────────────────────────────────┐
│ ‹返回  电台              21:04  ▂▄▆ 87%      │ 28 px header, stock-style
├────────────────────────────────────────────────────────────────┤
│  CH 02 / 05                                  北京 · 北京交通广播 │
│  北京交通广播                                                    │
│  路况出行 · 网络直播                        [换城市]  [漫游 换一个] │
│                                                                │
│  88   92    96    100   104   108   ← dial ruler, gold pointer   │
│  ────────▲────────────────────────     label BEIJING under dial  │
│                                                                │
│   ▂▄ ▄▆ █▇ ▆▄ ▃▂ ▁▁ ▂▃ ▁   ← 8 bars (bands), starfield behind   │
│                                                                │
│ ⏸ 正在播放          [上一台] [⏸ 暂停] [下一台] [- vol +]           │
└────────────────────────────────────────────────────────────────┘
```

Idle (2 min untouched): everything fades to opacity 0.15 except a big clock
`21:04` and slow particles ("星尘"); any tap wakes the page; radio keeps playing.

Picker page `RadioCityPage.qml`:

```
┌────────────────────────────────────────────────────────────────┐
│ ‹返回  选城市                                        自动定位     │
│ 最近: 中国之声  交通广播  动感101 …            (最近听过的十个)     │
│ 全国 | 北京 | 上海 | 广州 | 深圳      ← letter strip BJ SH GZ SZ  │
│ ┌────────────────────────────────────────────────────────────┐ │
│ │ ▶ 中国之声        新闻综合                        (tap = play)│ │
│ │   经济之声        财经新闻                                     │ │
│ │   音乐之声        流行音乐                                     │ │
│ │   文艺之声        小说相声                                     │ │
│ │   经典音乐        经典音乐                                     │ │
│ └────────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────┘
```

### 3.2 State machine (the page + the shell supervisor)

```
              tap tile
 IDLE ──────────────► CITY_PICK ───tap station────────► BUFFERING
   ▲                     │  ▲                              │
   │ pop (keep playing)  │  │back                          │ feeder+gst alive
   │                     │  └───tap another station────────►├──► PLAYING ◄─┐
   └──────────────────────────────────────────────────────┘             │
                                   stall / process dead / playlist frozen│
                                        WATCHDOG: restart ≤3, backoff   │
                                              ├─ ok ────────────────────┘
                                              └─ fail ──► FAILED (提示: 连接失败，
                                                          试试下一个电台)
 PLAYING ──tap 暂停──► PAUSED (SIGSTOP gst) ──tap 继续──► PLAYING (SIGCONT)
 PLAYING ──2 min idle──► CLOCK (overlay, radio keeps playing) ──tap──► PLAYING
 ROAM: PLAYING + roam>0 ──interval──► BUFFERING(下一座城市随机台)
```

Phases live in `/tmp/vibewand-pen-cmd/radio.state.json`; the page polls it (1 Hz)
and `radio-vis.json` (10 Hz). The page never owns the pipeline; every action is a
verb, so leaving the page leaves the pipeline untouched.

### 3.3 pen_cmd verbs (all answer JSON ≤ 8 KB, one request at a time)

| Verb | Body | Does |
| --- | --- | --- |
| `radio-cities` | — | `radio_list.sh cities`: city list from the directory |
| `radio-list` | city id | `radio_list.sh list <id>`: stations of that city |
| `radio-start` | station id | `radio_start.sh <id>`: stop old, start feeder+gst detached, return at once |
| `radio-stop` | — | `radio_stop.sh`: kill order in §3.5 |
| `radio-pause` / `radio-resume` | — | SIGSTOP / SIGCONT the gst-launch pid |
| `radio-state` | — | cat `radio.state.json` (1 Hz polling; `GET /state/radio.state.json` once the hook supports it) |
| `radio-prefs` | — | read `radio-prefs.json` or defaults |
| `radio-save` | `{"city":..,"station":..,"roam":0}` | write prefs atomically |
| `radio-recent` | station id | push to recent list (dedup, cap 10) |
| `radio-roam` | minutes 5/10/30 or 0 | set roam; 0 stops; the page Timer calls `radio-start` with a random station |
| `radio-geoip` | — | `radio_geoip.sh`, returns `{"ok":1,"city":"bj"}` |

`radio-start` integration: `voice-start` in pen_cmd.sh calls `radio_stop.sh` before
recording (one line), per §2's decision.

### 3.4 JSON each side reads/writes

| File | Writer | Readers | Content |
| --- | --- | --- | --- |
| `/userdata/vibewand/unified/radio-stations.json` | the batch (built-in), hub refresh (v2) | `radio_list.sh`, `radio_start.sh` via sqlite3 | the directory (§3.9) |
| `/tmp/vibewand-pen-cmd/radio.state.json` | `radio_start/stop/play/roam` | page (1 Hz) | `{"phase":"buffering\|playing\|paused\|failed\|idle","station":"bj-01","city":"bj","name":"交通广播","tag":"路况出行","dial":"BEIJING","idx":1,"total":5,"since":1765712345,"err":""}` |
| `/tmp/vibewand-pen-cmd/radio-vis.json` | `pentools scope` (10 Hz) | page Timer (10 Hz) | §4.1 |
| `/userdata/vibewand/unified/radio-prefs.json` | `radio-save` | page, `radio-start` | `{"city":"bj","station":"bj-01","roam":10}` |
| `/userdata/vibewand/unified/radio-recent.json` | `radio-recent` | page | `{"items":["nat-01","sh-04",…]}` ≤ 10 |
| `/tmp/vibewand-pen-cmd/radio.pids` | `radio_start.sh` | `radio_stop.sh`, watchdog | one pid per line: feeder sh, gst-launch |

### 3.5 Playback pipelines

Progressive (mp3/aac, none in v1 but kept for the hub-refreshable directory):

On the pen (measured 2026-12-15) the chain has one more member: `pentools ts auto=1` between the
feeder and `gst-launch-1.0`. The pen's GStreamer 1.14.4 cannot demux a transport stream without
clock references, and the CNR and the Beijing streams carry none; the engine takes the packets
apart and the decoder gets bare AAC frames. The Shanghai, Guangzhou and Shenzhen streams are
bare AAC already and pass through it. And `decodebin` is kept: it typefinds the bare frames.


```sh
curl -4 -sS -L --speed-limit 2000 --speed-time 10 "$URL" \
| gst-launch-1.0 -q fdsrc ! decodebin ! audioconvert ! audioresample \
  ! audio/x-raw,format=S16LE,rate=16000,channels=1 ! tee name=t \
  t. ! queue ! alsasink \
  t. ! queue ! fdsink fd=1 \
| pentools scope -r 16000 -o /tmp/vibewand-pen-cmd/radio-vis.json
```

HLS (every v1 station):

```sh
radio_hls.sh "$URL" | <the same gst-launch chain>
```

`radio_start.sh` launches the whole chain detached (`& </dev/null >/dev/null 2>&1`),
records the feeder's pid in `radio.pids`, and a `radio_watch.sh` loop (5 s period,
itself started/stopped by radio-start/stop) restarts the chain up to 3 times with
2/5/10 s backoff when gst or the feeder died, or when `radio-vis.json` mtime is
older than 10 s (sound stopped flowing). After 3 failures: `phase:"failed"`.

Stop order (`radio_stop.sh`): kill gst-launch (pipe closes → feeder's curl hits
SIGPIPE/EPIPE) → kill feeder sh (its trap kills nothing else; a curl in flight
ends within its `-m` bound) → pentools exits on stdin EOF → remove pids and set
`phase:"idle"`. Never `killall curl` — other pages use curl too.

Pause = `kill -STOP <gst-pid>`; the feeder then blocks on a full pipe after ~64 KB
(one segment max) and the playlist keeps being polled. Resume = `kill -CONT`.

### 3.6 The HLS feeder `radio_hls.sh` (busybox sh + curl, validated on this Mac)

Full tested copy: `/tmp/radio-verify/radio_hls.sh` (ran 22-26 s into a file per
stream family; ffprobe decoded every output). The logic the pen will run:

```sh
while :; do
  pl=$(curl -4 -sS -m 12 --speed-limit 2000 --speed-time 10 "$base")   # poll
  case "$pl" in *#EXTM3U*) ;; *) sleep 2; continue ;; esac
  # master playlist: take first variant, then re-poll the media playlist
  # parse with awk: "EXTINF:<dur>,<anything>" then next line = url (CR stripped,
  # text after the comma tolerated — qingting writes "7.01, no desc")
  # per segment line not in the seen-set (last 64 basenames, query stripped):
  #   su = join(base, url)     # relative | /absolute | //host/path | absolute
  #                            # relative join strips the base's query first
  #                            # (satellitepull tokens)
  #   curl -4 -sS -m 20 --speed-limit 2000 --speed-time 15 "$su"
  # idle = EXT-X-MEDIA-SEQUENCE unchanged for ceil(TARGETDURATION/POLL)+2 polls
  #        (7 s segments, POLL=2 -> 6 polls ≈ 12 s) → exit 3, watchdog reconnects
  sleep "$POLL"    # POLL=2
done
```

Pacing needs no timers: `gst-launch` pulls at realtime, so after the first two
segments the pipe fills and curl blocks — download lead stays ≈ one segment.
`queue2` after `fdsrc` (`max-size-bytes=2097152`) holds ~30 s of CNR TS so a short
download gap never underruns ALSA. Measured stream rates that the pen must
sustain: CNR 204 kbps, Beijing 117 kbps, qingting 65 kbps — all trivial on 2.4 GHz.

Validated on the Mac without proxy: feeder → ffprobe gave `aac 44100 stereo,
77.3 s in 22 s` (qingting), `mpegts aac 48000, 79.9 s in 26 s` (CNR), `mpegts,
19.1 s in 18 s` (rbc 2 s segments); a Python stand-in (`feeder_sim.py`) piped into
ffmpeg for 16-22 s decoded with zero errors on all three families. Bugs found and
fixed on the way: CR in m3u8, text after the EXTINF comma, scheme extraction
leaving `https:://`, base query not stripped when joining relative segments.

### 3.7 City by public IP (`radio_geoip.sh`)

Verified services (no proxy, from this network, 2026-12-14):
`http://myip.ipip.net` → `当前 IP：…  来自于：中国 北京 北京  移动` (200, text/plain,
0.13-0.17 s, works over http and https); `http://cip.cc` → `地址	: 中国 北京 北京`
(200, 0.06 s, needs a curl User-Agent). `ip.useragentinfo.com` dead, pconline 403,
chinaz 301 — not usable. Chain:

```sh
line=$(curl -4 -s -m 4 http://myip.ipip.net)                       # 1
tok=$(printf '%s' "$line" | sed -n 's/.*来自于：中国 //p' | awk '{NF--; print $NF}')
prov=$(printf '%s' "$line" | sed -n 's/.*来自于：中国 //p' | awk '{print $1}')
[ -z "$tok" ] && {                                                # 2
  line=$(curl -4 -s -m 4 -H 'User-Agent: curl/7.58' http://cip.cc)
  tok=$(printf '%s' "$line" | sed -n 's/^地址[[:space:]]*: 中国 //p' | awk '{print $NF}' | sed 's/市$//')
}
# 3: map tok against the directory's city names; miss → "nat" (全国)
```

awk's `NF--` handles two-word provinces (黑龙江 哈尔滨 → city 哈尔滨). The result is
cached in `radio-state.json`; the picker's 自动定位 button calls `radio-geoip` once
per open (not automatically on every boot — a pen used in another city should not
silently change the default).

### 3.8 Persistence

QML cannot write files; all writes go through verbs (§3.3). Files are written
atomically (`write .tmp && mv`). `radio-prefs.json` is read when the page opens:
last city + station are preselected and `radio-start` is offered (not auto-started
at boot — a boot with sound must be a tap). `radio-recent.json` is prepended on
every successful `phase:"playing"` transition.

### 3.9 The station directory

`radio-stations.json` (5.6 KB) — 25 stations, all verified twice on 2026-12-14
from mainland China without a proxy (status 200, real audio ≥ 300 KB in 15 s,
ffprobe-confirmed codecs; identity from radio-browser.info and qtfm.cn channel
pages). 全部为 HLS: CNR `ts-aac` 10 s segments (48 kHz stereo, 204 kbps), Beijing
rbc.cn `ts-aac` 2 s segments (48 kHz stereo, 116-118 kbps), qingting `aac` ADTS
7 s segments (44.1 kHz stereo, 64-65 kbps). No master playlists, no tokens, no
session URLs. Layout: `$.cities[]` each `{id,name,py,dial,stations[]}` with
station `{id,name,tag,py,url,kind,seg,dur,kbps}`.

Exact reads on the pen (`sqlite3 :memory:`, JSON1 — `readfile`/`json_each` are the
same functions `ask_once.sh` already uses):

```sh
# list cities
sqlite3 :memory: "select json_group_array(json_object('id',c.value->>'id','name',c.value->>'name','py',c.value->>'py','dial',c.value->>'dial')) from json_each(readfile('/userdata/vibewand/unified/radio-stations.json'),'$.cities') c;"
# stations of one city ($C = city id, e.g. bj)
sqlite3 :memory: "select json_group_array(json_object('id',s.value->>'id','name',s.value->>'name','tag',s.value->>'tag')) from json_each(readfile('…/radio-stations.json'),'$.cities') c, json_each(c.value,'$.stations') s where c.value->>'id'='$C';"
# resolve a station id ($S = e.g. sh-01)
sqlite3 :memory: "select s.value->>'url', s.value->>'kind', s.value->>'seg', s.value->>'dur', c.value->>'dial' from json_each(readfile('…/radio-stations.json'),'$.cities') c, json_each(c.value,'$.stations') s where s.value->>'id'='$S';"
```

Station ids are `[a-z0-9-]+` so shell quoting is safe; `radio_start.sh` still
rejects anything else. If the file is missing or `json_valid` fails, `radio_list.sh`
falls back to a 5-line inline national list baked into the script.

### 3.10 UX rules

Labels short and Simplified Chinese (孩子四年级). Buttons ≥ 40 px wide. Tap targets
from ChatPage.qml's pill style (`#1f2756` body, `#5b659e` border, pressed
`#303a72`, text `#ffe9ad`). Starfield: one `Repeater` of ~40 small `Rectangle`s,
positions animated by `Behavior on x/y` only (GPU weak: transforms and opacity
only, no Canvas, no gradients per-frame). Bars: 8 `Rectangle`s with
`Behavior on height` 100 ms. The dial pointer is an `x` translate. Clock page
cross-fades by opacity.

## 4. Needs from `pentools`, the hook and the shell

### 4.1 `pentools scope` — the 星尘 contract

Invocation: `pentools scope -r 16000 -o /tmp/vibewand-pen-cmd/radio-vis.json`,
stdin S16_LE mono 16 kHz from the pipeline's tee (19 200 B/s). Every 100 ms
rewrite the state file atomically (tmp + rename) with:

```json
{"t":1765712345678,"ok":1,"level":57,"peak":214,
 "bands":[12,45,90,120,86,40,18,7],
 "wave":[128,131,…,127]}
```

- `level` 0-100: RMS×100 of the last 1920 samples (128 ms).
- `peak` 0-255: max |sample|/128 of the tick.
- `bands`: 8 ints 0-255, Goertzel power (cheaper than FFT) at 8 log-spaced edges
  60/140/320/700/1500/3200/7000/16000 Hz → 8 bands, each normalised against the
  rolling max of the last 3 s (auto-gain, so quiet stations still dance).
- `wave`: 32 ints, every 60th sample mapped to 0-255 centred at 128 — the idle
  clock's "流动声纹".
- `ok` 0 when level<2 for 10 s (the page then shows 信号弱 instead of dead bars).
- Rate: exactly 10 Hz; if CPU-bound, 5 Hz is acceptable (the page interpolates).

### 4.2 The hook

- The already-shipped `POST /<verb>` is enough for control verbs.
- `GET /state/<name>` (planned) is wanted for `radio-vis.json` at 10 Hz and
  `radio.state.json` at 1 Hz — popen-per-100 ms would spawn ~700 shells/hour.
  Until it lands, the page polls `radio-vis` at 5 Hz via POST as a stopgap and
  renders bars at 2 Hz.

### 4.3 The shell

`pen_cmd.sh` gains the `radio-*` cases (§3.3); new files beside it:
`radio_list.sh`, `radio_start.sh`, `radio_stop.sh`, `radio_watch.sh`,
`radio_geoip.sh`, `radio_hls.sh`, `radio_prefs.sh` (prefs+recent), `radio_roam.sh`.
All POSIX sh, no bashisms, no `local`, files < 49 KB each. `radio_start.sh` must
work when called twice in a row (idempotent). One request at a time on 18791 is
respected: radio-start returns immediately.

## 5. Risks and what must be measured on the real pen

| # | Risk | Probe (on the pen) | Go / no-go |
| --- | --- | --- | --- |
| R1 | Streaming playback through gst-launch never ran on the pen | `curl -4 -sS https://ngcdn001.cnr.cn/live/zgzs/index.m3u8` then `sh radio_hls.sh <url> \| gst-launch-1.0 -q fdsrc ! decodebin ! audioconvert ! audioresample ! audio/x-raw,format=S16LE,rate=16000,channels=1 ! alsasink` for 30 s | Sound within 10 s; no gst error spam; still audible at t=30 s |
| R2 | `decodebin` may not typefind a TS/ADTS pipe; elements may be missing | `gst-inspect-1.0 decodebin tsdemux aacparse faad mpegtsdemux queue2` | All found; if `aacparse` missing, feed `faad ! audioconvert` directly |
| R3 | CPU headroom on 4×A35 while the stock app runs | same pipeline + `top -b -n 1` twice | gst+feeder+pentools < 60 % total, pen responsive |
| R4 | `alsasink` through plug→softvol→dmix with the stock app already playing | stock app idle, run R1; then trigger a stock sound | Radio audible; no device-busy error (aplay already proven to share) |
| R5 | `SIGSTOP`/`SIGCONT` pause behaviour | start R1, `kill -STOP` 10 s, `kill -CONT` | Resumes without ALSA underrun error; if it errors, switch pause to kill+restart of gst with feeder kept |
| R6 | Wi-Fi throughput on the pen (esp. phone hotspot) | `curl -4 -sS -o /dev/null -w '%{speed_download}\n' -m 10 <zgzs url>` | ≥ 250 KB/s (2 Mbps) — 20× the 204 kbps needed |
| R7 | Feeder shell CPU | `ps -ef` + `top` during radio_hls.sh | feeder < 5 % CPU (it wakes once per 2 s) |
| R8 | `sqlite3 readfile` on the pen | `sqlite3 :memory: "select length(readfile('/userdata/vibewand/unified/radio-stations.json'));"` | returns 5585; else bake the directory into radio_list.sh |
| R9 | qingting/rbc/CDN reachability from the pen's network (this Mac ≠ pen) | per-station: `curl -4 -sS -m 10 -o /dev/null -w '%{http_code} %{size_download}' <url>` | 200 and ≥ 20 KB in 10 s for every directory entry |
| R10 | Battery drain while streaming | full charge, radio 30 min, note Δ% | ≤ 8 %/30 min acceptable; else auto-stop after 60 min idle without touch |
| R11 | Hook `GET /state/<name>` latency at 10 Hz | once built: 100 polls, time them | p95 < 30 ms; else vis drops to 5 Hz |
| R12 | Long-run stability (segment expiry, clock drift, CDN rotation) | unattended 60 min on one station per family | ≤ 2 watchdog reconnects, no manual restart |

## 6. Build order (each step's done-check), v1 vs later

1. **Directory + picker page, no audio.** `radio-stations.json` + `radio_list.sh`
   + `RadioCityPage.qml`. Done: cities and both lists render; letter strip jumps;
   sqlite queries (§3.9) answer in < 100 ms on the pen.
2. **First sound.** `radio_start/stop.sh` + progressive/HLS pipeline, CNR first.
   Done: R1 passes; `radio-stop` leaves zero `gst-launch`/feeder processes
   (`ps -ef | grep -c gst-launch` = 0).
3. **Keep-playing + pause + prev/next + watchdog.** Done: leave page and return —
   UI rebinds, no second pipeline; pause/resume works (R5); watchdog restarts after
   a killed feeder within 15 s; `radio-state.json` phases observed in order.
4. **Visualiser.** `pentools scope` wired to the tee; page Timer reads vis.
   Done: bars track speech/music at 10 Hz (R3 CPU bound); `ok:0` shows 信号弱.
5. **City, roam, recent, prefs.** `radio_geoip.sh` + roam Timer + recent/persist
   verbs. Done: kill + reboot the app → picker opens on last city/station; recent
   list has ≤ 10 unique ids newest-first; roam hops at 5/10/30 min and `换一个`
   hops immediately.
6. **Polish + batch.** Idle clock, offline/error texts, batch push (all files
   < 49 KB), e2e sim checks for the verbs' JSON. Done: 60 min unattended (R12);
   the batch applies and rolls back clean.

v1: everything above — 5 cities (全国/北京/上海/广州/深圳), 25 stations, listen,
pause, prev/next, volume, city picker with letter strip, recent ten, persistence,
visualiser, idle clock, roam, geo-locate.
v2: hub endpoint `GET /radio/stations.json` (+ version) and a `radio-update` verb
that curls it at home, validates with `json_valid`, and atomically replaces the
directory; more cities via that refresh; on-screen 拼音首字母 station search once
v2 adds many cities; a small 电台播放中 chip on CastleHome (needs coordination with
the home screen's owner); MP3 fallback stations for families that want them.
