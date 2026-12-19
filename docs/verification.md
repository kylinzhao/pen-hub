# Verification

A requirement of `docs/brief.md` section 3 is done only when it holds on the real pen or on the real server.
Every entry below carries its time on the dev Mac's clock (CST), what was measured, and the command or file
that reproduces it. An entry exists only after the check ran. Evidence files are in `docs/evidence/`, named
with the time they were taken.

## 朗读 removed, 2026-12-17

The owner's word, after what 朗读 was had been explained (the page of the texts pushed from the backend's 推送朗读 page): “这个功能没什么用，删掉”.

**What was found before the removal (11:20, read on the pen and in the code).** In the one system a push could not reach the pen: the hub speaks to a pen only through the TCP session `vibewandd` holds (`app.py`, `_serve_pen`), the wrapper starts `vibewandd` in wand mode only (`pen-scripts/dicpen`), and a push that does not reach the pen is not kept. No `vibewandd` was on the pen (`ps -ef`), so the page could never have got a new text. The pen had no Wi-Fi at the time (`ip -4 addr show wlan0`: no address; `ping 192.168.50.203`: Network is unreachable), and `readaloud_once.sh list` on the pen answered `{"ok":false,"items":[],"error":"offline"}`, which the page shows as 没有连上家里服务器.

**Removed** (branch `poteto/drop-readaloud`, from the trunk at b39bc1c). On the pen's side: the card 朗读 (说与听 is three tall cards now: AI 聊天, 语音速记 and 录音, with their sigils and names drawn tall), `ReadaloudPage.qml`, `readaloud_once.sh` and the dispatcher's two verbs. In the hub: `readaloud.py`, `webtext.py`, `POST /api/speak`, `GET /api/readaloud`, the backend page `/readaloud` with its three forms, and `readaloud_path`. In the wand-mode launcher and its home (not shown since the castle, still checked): the list `launcher:read`, the tile `read` and the sigil `read`. Their checks went with them: `tests/e2e/test_pushed_read_aloud.py`, `test_backend_read_aloud.py`, `test_read_aloud.py`, `tests/test_speak_api.py` and `tests/test_webtext.py`. `deploy/203/checks.py` no longer expects the page, the API or `readaloud.jsonl`. R7 is out of the brief.

**On the pen** (batch `drop-readaloud-1`, narrow on purpose: the music library's session had put `music-2` on the pen at 11:37 with a dispatcher of its own, which this batch leaves alone).

- About 11:52, `tools/pen_batch.sh check drop-readaloud-1` passed: the home on flash was the trunk's of 2026-12-16 (60faf7de…) and no RAM mount covered `/userdata/vibewand`. A wrong hash in the guard had refused the same check a minute before, as a guard should.
- 11:53:10, `tools/pen_batch.sh apply drop-readaloud-1`: ten files written and verified (CastleHome.qml bf6d4529… and nine pictures). post.sh took `ReadaloudPage.qml`, `readaloud_once.sh`, `sig-read.png`, `glow-read.png` and `label-read.png` off the pen into `/userdata/vibewand/pen-hub-bak/drop-readaloud-1/`; the fifteen backups are on the Mac too, under `sogou-wand/pen-backups/drop-readaloud-1/`.
- About 11:55, `tools/pen_restart.sh`: restarted through the wrapper in 8 s, one app, the hook `{"ok":true}`, `pen-hub preload` to `CastleRoot.qml`, 0 QML problems in the new log, `bl_power=1 dpms=On enabled=enabled VOP ACTIVE`. The tool had looked for the wrapper under sg_launch's pid of 2026-12-15 and found nothing after the reboot; it now finds sg_launch by name.
- The page as the pen's own Qt draws it from the same bytes: `docs/evidence/2026-12-17T1157-pen-home-p2.png` (also the 说与听 panel of the README's `home-pages.png`).
- Rollback, one command: `tools/pen_batch.sh rollback drop-readaloud-1` (the ten files back, and the five from the backup).

**Not done here.** Nobody has tapped the new page by hand. 203 still runs release 60906e5796b9, whose backend keeps the 推送朗读 page until the next release. The dispatcher on the pen is music-2's and still names the two readaloud verbs: nothing calls them, and the trunk's dispatcher, without them, goes with the next whole batch or with the music library's branch once it is on this trunk. The batch folders keys-1, translate-1, voices-1 and recorder-2 keep the snapshots they were.

## R6 offline memo update, 2026-12-16

- `TRANSPORT=usb tools/pen_batch.sh check memos-1` passed on the TR205. With an empty hub configuration, the staged helper saved a synthesized 16 kHz WAV as an MP3. The staged share server listed the memo and its downloaded bytes matched the file on the pen.
- At 15:53:28 CST, `TRANSPORT=usb tools/pen_batch.sh apply memos-1` installed and verified six files. The running app answered `POST http://127.0.0.1:18791/rec-memo-state` with `ok: true`. A second probe used the installed helpers, the pen's `wlan0` address and an isolated directory in RAM. The page, listing and byte-identical MP3 download all passed.
- Still pending for R6: record by hand, reboot, download from a second device on the same Wi-Fi, and reopen the memo page while connected to 203 to check all three transcriptions and their export.

## Recording and memo QR sharing, 2026-12-16 16:19 CST

`TRANSPORT=usb tools/pen_batch.sh apply share-qr-1` verified all four installed files. The pen rendered the installed QR panel using an address issued by `rec-share-on`. macOS Vision decoded the same address, and an HTTP request to it on the pen returned the recordings page. Physical phone-camera scanning remains to be checked.

## State at 2026-12-15 06:15

| # | Requirement | State | What holds now / what is still needed by hand |
| --- | --- | --- | --- |
| R1 | Scan and look up | NOT VERIFIED (wiring ready) | `services-1` is live on the pen. After the pen's reboot at 10:55 the wrapper is pid 880; at 09:21 the owner had tapped 查词典 and gone into the factory app. The dictionary is offline, so it works away from home too. Needs hands on the pen: scan 5 English words (check meaning + auto pronunciation) and 1 Chinese sentence on video. |
| R2 | The function list is the home screen | PARTIAL (the castle is the stock app's first page, from flash since 12-14 18:07) | The owner approved the look of `launcher-2` on the real screen (“屏幕夜景可以”). `unified-1` is on flash (21 files since 12-15 06:44, with the recorder's and the plan's files in it): the castle is the stock app's first page, the stock pages open on the same stack and back returns to the castle, all in one process. Needs hands on the pen: a tap on all 9 items on video, and the back gestures (N7). |
| R3 | 问百科 and AI 聊天 | PARTIAL (pen->203->Hermes wire verified; roaming answered live) | Cap raised to 200 chars per owner ruling (2026-12-14). Real-pen probe via `/etc/hosts` -> 203 -> Hermes answered in 9 s. Away from home, from flash over the phone hotspot (12-14 20:52): `POST 127.0.0.1:18791/ask` answered in 4 s without a search and 6 s with one Tencent WSA search, spoken aloud. A spoken question away from home is heard by the Ark Agent Plan's recogniser in 1.2 s (12-15). Needs hands on the pen: 10 问百科 + 10 AI 聊天 spoken questions, video, and N2 stock-app patience. |
| R4 | Conversation translation | PARTIAL (pen->203->Hermes TLS wire verified) | Real-pen probe via `/etc/hosts` + trusted root CA -> `https://api.zhiyin.sogou.com/apis/mt/v1/translate_text` -> 203 -> Hermes succeeded for zh->en (4 s), zh->ja (3 s), zh->fr (4 s) after fixing session isolation (`60906e5`); TTS MP3 for zh/en/ja/fr all HTTP 200 in 1–6 s; faster-whisper heard French on 203 in 1.9 s (warm 1.3 s). Needs hands on the pen: 5 zh, 5 en, 1 ja, 1 fr spoken translations. |
| R5 | Word book, history and the backend | PARTIAL (sync, login, search, exports verified) | `sync_lookups.sh` on the pen pushed 10 real SQLite rows (`1..10`) to `192.168.50.203:8790/api/pen/lookups` (07:58:12). Owner passphrase set on 203; real login (`POST /login`), `/words`, `/history`, search (`?q=ove`, `?q=ev`), and CSV/XLSX exports (`/api/{words,history}/export.{csv,xlsx}`) all verified HTTP 200 on 203 (08:03–08:10). Needs hands on the pen: scan 10 fresh words and confirm they appear and export. |
| R6 | Voice memos and the backend | NOT VERIFIED (backend ready) | `/memos` page and `/api/memos/export.{csv,xlsx}` return HTTP 200 on 203 (08:03). The pen holds the button, records, and would send the WAV to `POST /api/pen/voice-memo`; away from home it says 速记要连上家里服务器才能保存 and answers `offline`. Needs hands on the pen at home: speak 3 memos and check them in the backend. |
| R7 | Pushed read-aloud | REMOVED (2026-12-17) | The owner dropped 朗读 (“这个功能没什么用，删掉”); the entry at the top says what went. Before that: `/readaloud` page returns HTTP 200 on 203 (08:02). Needs hands on the pen: push a 200-char text from the backend, confirm the pen reads every character and shows it in 朗读, on video. |
| R8 | Online on the home server | PARTIAL (server + pen wiring verified) | Both services run under launchd on 203 (`release 60906e5796b9`, restart test passed); pen `config.json`, `/etc/hosts`, CA trust, `vibewandd` (`192.168.50.203:8766`), `capture_helper.sh`, and `sync_lookups.sh` all point at 203 with nothing running on the dev Mac (`hub` stopped at 01:39). Since about 10:55 the pen is away from home with no Wi-Fi: none of the hub-backed functions work there, and it connects again by itself on the home network. Needs post-restart spot-check of R1–R7 by hand. |
| R9 | The brain is down | NOT VERIFIED (e2e verified) | 28 s turn budget in hub and failure sentences in gateway proven in automated tests. Needs live test: stop Hermes on 203, ask once on the pen, confirm graceful failure and recovery after Hermes returns. |
| R10 | Read a line through the camera | PARTIAL (every link measured on its own; the whole path with printed text not yet) | On the pen: `CapturePage.qml` asks `127.0.0.1:18791`, the helper takes four NV12 frames with the lamp on in about 3.5 s and speaks what it read (since 12-15 in the plan's voice when the pen has a network). Away from home the camera's JPEG goes to GLM-4.6V (5 s on a blank desk, 12-14 20:52); at home to `POST /api/pen/read-photo`, which answered the pen's own fixture in 0.88 s on the development Mac. Still needed, at home: that route on 203, printed Chinese and English under the pen, the time from tap to speech, and how much of a line one frame holds (N8). |

`uv run pytest`: **764 passed** (0 deselected, 0 failed) on `poteto/integration` at 12-15 06:5x, after `poteto/recorder` was merged into it: 545 on this line (539 before, plus 6 for the plan's ear, its voice, the one stop script, the rebuilt ear and the JSON lines the helpers print) and the recorder's own checks. One of the recorder's timed checks (`test_the_state_tells_whether_one_runs_for_how_long_and_what_is_filed`) failed once in a full run under load and passed alone and in the next full run. `uv run ruff check` and `ruff format --check`: clean.

Two things hold the rest back on 12-15. The owner's GLM key went over its weekly allowance at some time before 06:04 (HTTP 429, code 1310, “您已达到每周/每月使用上限，您的限额将在 2026-12-15 10:50:53 重置”), so away from home the pen hears a question and then has to report `glm_failed` until then; 识图朗读 away from home uses the same key. And 203 still runs `release 60906e5796b9`, without the read-photo and voice routes, until the Mac is home.

## One system on the pen: the castle inside the stock app (2026-12-14 afternoon)

The owner's word at 14:4x: “目标是尽量不要切回原厂系统”, then “just do it”, 识图朗读 first. `/oem/bin/dicpen` on
the pen imports `QQmlApplicationEngine::load(QUrl const&)` and three `QUrl` and `QString` functions from the
system's Qt 5.9.4 by name (read with `strings` on the pen), so a preloaded library can answer that one call.
`pen-unified/libqthook.so` is 9,864 bytes, built on the Mac by Apple clang for aarch64 Linux with no headers and
linked by rust-lld.

Everything below ran on the real pen from RAM (`/tmp/pen-hub-preload`), with the wrapper paused and nothing
written to flash. The log is `docs/evidence/2026-12-14T1619-unified-round-trip-log.txt`.

| Time | What happened |
| --- | --- |
| 15:11 | First try: the hook called the real load with an empty URL. Its `QString` return was read from the wrong register (a C++ class returned by address in x8). The stock app showed no page; nothing else was touched |
| 15:13 | `load -> file:///tmp/pen-hub-preload/CastleRoot.qml`; the stock status bar over the castle; 0 QML warnings. `2026-12-14T1513-unified-castle-in-stock-app.png` |
| 15:19 | One process: depth 1 (castle) at 15:19:02, `pushPage(page_dictionary_main)` gives depth 2 at 15:19:07, `pop()` gives depth 1 at 15:19:15. `2026-12-14T1519-unified-dictionary-page-in-process.png` |
| 15:49 | The hook's own server on `127.0.0.1:18791`: `/health` `{"ok":true}`; `/capture` took the frames and answered `offline` |
| 15:57 | `CapturePage.qml` did `POST /capture`; the server saw `POST /capture HTTP/1.1`; the page got status 200 |
| 16:19 | Production helper, no hub: the photo was taken, the upload failed, and the pen spoke 没有连上家里服务器 (`/tmp/vw_tts.wav` 68,524 bytes, speaker `RUNNING` from +18.0 s). `2026-12-14T1634-unified-capture-page-hub-offline.png` |

Two findings on the way: `adb reverse` is refused by this pen's adbd (`adb: error: closed`), so the cable cannot
carry a hub; and the stock app's QML `ttsManager.play(text, "zh-cmn-Hans-CN")` made no sound and logged nothing,
so the page has the helper speak through `vibewandd --tts-test` instead (aplay `-D default`, which works while
the stock app runs: it holds no audio device).

**Hermes first, GLM second (the owner's choice of `https://open.bigmodel.cn/api/anthropic`).** With Hermes
unreachable, the merged `FallbackAgent` answered two child questions in 2.00 s (132 characters) and 2.14 s
(105 characters), and translated stateless in 2.72 s (en), 0.83 s (zh), 1.94 s (ja) and 0.99 s (fr). The key is
in `sogou-wand/.audit/203/glm-direct.env` (mode 600) and now in `.audit/203/env`; it is in no repository.

**Batch `unified-1` is filled and checked, not applied.** Seven files (the hook, the helper, three QML files,
and the wrapper in two places), 53.6 KB in all, every one under the USB limit. `check` passed on the pen in RAM at
16:17. It waits for the owner's confirmation.

## The rest of the single system (2026-12-14, 17:25 to 18:10)

The owner pre-authorized writes at about 17:25 (“后续所有的修改，你测试通过后都可以直接写入，不需要跟我确认”).
`unified-1` went to flash at 17:26:27 with eight files, and again at 18:07:53 with
fifteen: the hook, seven helpers, six QML files and the wrapper in two places. From
flash, 18:08: `pen server listening on 127.0.0.1:18791`, `load ->
file:///userdata/vibewand/unified/CastleRoot.qml`, 0 QML warnings, `/health`
`{"ok":true}`, stack at depth 1, all under the wrapper's supervision.

| What | Time | Result |
| --- | --- | --- |
| Pen on the owner's phone hotspot (`yunlaba`, pen 10.148.7.137) | 16:5x | Strict TLS to open.bigmodel.cn and api.wsa.cloud.tencent.com with the factory CA bundle |
| `capture_once.sh read-file` on the pen's own OCR sample, GLM-4.6V | 17:05 | 4 s, `小猫在花园里追蝴蝶。The quick brown fox` |
| `capture_once.sh capture`, real camera to JPEG to GLM-4.6V, desk with no text | 17:06 | 6 s, `empty`, as it should be |
| `ask_once.sh "恐龙为什么会灭绝？"` on the pen | 17:06 | 8 s, no search |
| `ask_once.sh "今天北京天气怎么样？"` on the pen | 17:06 | 7 s, one WSA SearchPro call, the day's weather (sunny, −1 °C, −9 °C) |
| Hub `POST /api/pen/read-photo` on the dev Mac, real Vision | 16:29 | 0.88 s |
| `FallbackAgent` with Hermes unreachable, dev Mac | 16:4x | Two answers in 2.00 s and 2.14 s; translation in 0.83 to 2.72 s |
| GLM-4.5-Air with the `web_search` tool, dev Mac | 17:0x | Dinosaur: no search, 4.20 s. Beijing weather: one search, 3.04 s |
| The pen's ear: `arecord` two seconds through the hold-to-talk helper | 17:58 | 16 kHz mono, 2.00 s, peak 32401, RMS 1174 |
| Offline TTS speed on the pen (`vibewandd --tts-test`, synthesise and play) | 18:03 | 6 characters 1 s (1 s of sound); 20 characters 6 s (4 s); 30 characters 7 s (5 s); 54 characters 14 s (11 s) |
| `speak_once.sh`, 143 characters, first sound | 18:01 | After 1 s |
| Our pages opened on the stock stack from RAM: chat (with a question asked), memo, 朗读 | 17:55 | `2026-12-14T1755-unified-{chat,memo,readaloud}-page.png`, 0 QML warnings. The chat shot shows 没有听清 because the hotspot had dropped by then |
| Hold-to-talk, memo and 朗读 with no network | 17:58 | Each answers `offline` and says so |

Three things did not go as planned. GLM's transcriptions model (`glm-asr`,
`glm-asr-2512`) and `glm-4-voice` answer 429 “余额不足或无可用资源包” with the owner's
key, so away from home the pen has no ear; the page says so and offers its ready
questions. `adb reverse` is refused by this pen's adbd (`adb: error: closed`), so
the cable cannot stand in for the hub. The stock QML `ttsManager.play(text,
"zh-cmn-Hans-CN")` made no sound and logged nothing, so the helpers speak through
`vibewandd --tts-test`.

**Live over the phone hotspot from flash (`yunlaba`, `10.148.7.137`, 20:52):**
- Fixed `CastleHome.qml` Wi-Fi icon (`wifiManager.connectSsid !== "" || globalManager.netAvailable`: bright icon + sky-blue dot on external Wi-Fi, golden dot when home 203 portal responds 204) and `pen_cmd.sh` (`ASK_SPEAK=1` for `/ask`), applied `unified-1` (15 files verified) and restarted the wrapper PID so `/oem/bin/dicpen` runs with `PEN_HUB_CAPTURE_CMD=/userdata/vibewand/unified/pen_cmd.sh` (0 QML warnings).
- `POST 127.0.0.1:18791/ask` (“为什么天空是蓝色的？”): **4 s**, `searched: false`, 132 chars, spoken aloud automatically.
- `POST 127.0.0.1:18791/ask` (“今天北京天气怎么样？”): **6 s**, `searched: true` (GLM -> Tencent WSA SearchPro -> GLM), 76 chars live weather, spoken aloud automatically.
- `POST 127.0.0.1:18791/capture` (real camera JPEG 38,687 B -> `glm-4.6v`): **5 s**, `empty` on blank desk.

Not measured yet at 21:03: a printed line read from tap to speech; 识图朗读, 语音速记 and 朗读 against 203,
which still runs `60906e5796b9` without these routes. The spoken question away from home found its ear in the
next section.

## The plan's ear and voice (2026-12-14 22:28 to 2026-12-15 06:15)

The owner opened a Volcano Agent Plan on the evening of 2026-12-14 (“我还是开了火山的 agent plan … 你接一下试试”).
Its key is in `sogou-wand/.audit/203/ark-plan.env` (mode 600) and in the pen's `/userdata/vibewand/cloud.env`
(290 bytes, mode 600, since 06:11); it is in no repository. The plan carries speech only: its text models may not
be called through an API, so the brain away from home stays GLM. Raw outputs:
`docs/evidence/2026-12-14T2215-plan-ear-and-voice.txt`.

| What | Time | Result |
| --- | --- | --- |
| Plan TTS over HTTPS from the pen, `POST /api/v3/plan/tts/unidirectional` | 12-14 22:28, 23:25 | `wav`, `mp3` and `pcm` all answer; a 16 kHz WAV of 9 characters is 58,068 bytes in 1.26 s; TLS trusted with the factory CA bundle |
| Plan ASR from the Mac (Mac clock), `wss://openspeech.bytedance.com/api/v3/plan/sauc/bigmodel_nostream` | 12-15 00:03 | The 9-character question heard in 0.44 to 0.56 s, with or without gzip, with or without spaces in the JSON |
| `pen-unified/arkasr.so` on the pen, the same recording | 12-15 00:10 | `恐龙为什么会灭绝` in 1.15 s, twice |
| Connections that stall (packets sent, none acknowledged) | 00:09 to 00:4x | With the default segment size 3 of 12 sessions never finished (9.8 to 10.1 s, then given up). With segments of 1200 bytes: 12 of 12, and with it fixed in the program 10 of 10, 1.04 to 1.56 s |
| One session, timed inside `arkasr.so` | 00:5x | Connected at 0.35 to 0.6 s, all 58 KB of sound written by 0.5 to 0.8 s, the words at 1.0 to 1.3 s. The same after 45 s idle, four times |
| The old sentence cutting, traced | 05:5x | The pen's sed sees bytes, so `[。！？；!?;]` matched single bytes of those marks wherever they fell, inside other characters too: a 65-character text began with a 2-byte piece (half of 因) and came out in fragments of 2 to 34 bytes |
| `speak_once.sh` with the plan's voice, 65 characters (13.4 s of sound) | 05:5x | First sound at 1.5 s, finished at 14.6 s. 182 characters: first sound at 1.3 s, finished at 37.2 s |
| The same text in the pen's own voice, cutting now by characters | 05:5x | 16.4 s for 65 characters in six pieces; 5.1 s for 17 characters |
| A wrong plan key | 05:5x | The pen says the text itself, 3.6 s for 9 characters |
| aplay and a pipe | 05:5x | A WAV from a file: 13.7 s. The same WAV through a pipe: 54.7 s, whatever aplay's buffer options. Bare PCM through a pipe: 13.7 s |
| `unified-1` to flash | 06:11, 06:15 | 17 files verified each time: the hook, `arkasr.so`, seven helpers, six QML files, the wrapper in two places |
| `unified-1` to flash again, now with the recorder | 06:44 | 21 files verified: the same and the recorder's four files, with the castle home and the dispatcher carrying both features (next paragraph) |
| From flash through the hook | 06:15 | `POST /stop-tts` `{"ok":true}`. `POST /voice-ask` with a recorded question: heard and passed to the brain in under 5 s, which answered `glm_failed` (the GLM cap). The plan's voice from flash: 14.5 s for 13.4 s of sound. `/stop-tts` in the middle of a long answer: curl, aplay and the script gone 1 s later, speaker idle. With no plan key: the pen's own voice, 5.1 s |
| The voice turn with a stand-in for the brain, helpers in RAM | 06:0x | The recognised question reached `ask_once.sh` as `$1` with `ASK_SPEAK=1`, and the answer was spoken; a silent recording answers `no_speech`; a memo away from home answers `offline` |

Five things were learned the hard way. The pen's glibc 2.29 dies with a bus error when its loader is asked to
run a shared object as the program, even one that only writes "hi", so `arkasr.so` is a constructor in a
preloaded library, entered as `LD_PRELOAD=.../arkasr.so /bin/true`, the way `libqthook.so` enters the stock app.
Without SNI the service shows a certificate for another name, so the ear sends the host name and lets
`X509_check_host` judge the certificate. The first request it sent had one brace too many after the audio object
and the service rejected it every time with a message that pointed at the wrong place (index 100); a test now
parses the request as JSON and rebuilds the ear from its source to compare bytes. On the pen's Wi-Fi `test1`
full-size segments vanished on a quarter of the new connections, never to recover: `/proc/net/tcp` showed 27 KB
queued with the retransmission count climbing, and the connection keeps its segments at 1200 bytes since. And
aplay reads a WAV header from a pipe wrongly and plays at a quarter of the speed, so the plan is asked for bare
PCM and what it sends goes straight into `aplay -t raw -f S16_LE -r 16000 -c 1`.

**What the pen does with a sentence now.** `speak_once.sh` asks the plan for the whole text in one request and
plays it as it arrives; when the plan cannot be reached or says no, the pen's own voice says it sentence by
sentence, cut by `sqlite3` (at 。！？；!?; and newlines, a sentence over 100 characters at its first comma past
the 60th). `stop_speech.sh` is the one script that silences the pen, and every helper calls it. `voice_once.sh`
away from home: the recording to `arkasr.so`, once more on a new connection when the link stalls, then the words
to `ask_once.sh` with `ASK_SPEAK=1`; it answers `no_speech`, `asr_unavailable` or `offline` as the ear's exit code
says. At home nothing changed: the WAV still goes to the hub first.

**Two sessions wrote to the same pen that night.** The recorder session (branch `poteto/recorder`) applied its own
batch `recorder-1` at 06:00: the same single system plus its four files, with a 录音 pill on the castle and a `rec-*`
case in the dispatcher. The two applies above, at 06:11 and 06:15, then replaced that castle home and that dispatcher
with this branch's versions, which had no recorder in them, so for half an hour the pen carried the recorder's files
with no way in. Found at 06:3x from the files in `/userdata/vibewand/unified/` and the 06:00 backup directory. The
recorder's bytes on the pen were its committed branch, byte for byte, so the repair was a merge in git:
`poteto/recorder` into `poteto/integration` (two conflicts, both in the batch's `make.sh` and `check.sh`; its
`recorder-1` is `unified-1` under its own name, so that was generated again and its file count is 21 now), then the
merged batch at 06:44:45. From flash through the hook at 06:46, after a restart of the stock app (0 QML warnings):
`POST /rec-state` `{"ok":true,"rec":false,"sec":0,"count":3,"bytes":64080,…}`, `POST /stop-tts`
`{"ok":true}`, `POST /voice-start` then `/voice-ask` on silence `no_speech`. The rule that one session drives
the pen at a time (`docs/brief.md`) was not kept tonight; `tools/pen_batch.sh` has no lock, so a session that means
to write should first look at what is on the pen.

**Still open.** A spoken question answered by a brain away from home (the GLM cap lifts at 10:50:53 on
2026-12-15), and any of it by hand on the pen.

## The recorder (RA1 to RA4, 2026-12-14 21:45 to 2026-12-15 06:51)

The requirements are in `brief.md` section 10, the design and the numbers behind it in
`docs/research/recorder.md`. Everything here ran on the real pen `47834a6b4c257c36` over its USB
cable, with the launch session sharing the pen that night: every run waited for the pen to be quiet.

| # | Requirement | State | What holds now / what is still needed by hand |
| --- | --- | --- | --- |
| RA1 | Record on the pen | PARTIAL (the helper records from flash through the hook; the pill's tap is fixed by reading and not yet tried by a finger) | From flash, 01:02:46 and again 06:45:38: `rec-start` through `127.0.0.1:18791`, `rec` true seconds later with `arecord` and `lame` alive, `rec-stop` answered the length and the bytes, and `index.tsv` holds the line. The review found that the 录音 pill could not be tapped (the 查词典 tile took it); it is lifted since 06:49:55 on the pen. Still needed: a tap on 录音 on the pen, a recording made by touch, a photograph of the page. |
| RA2 | Off over the cable | VERIFIED from the real pen (the page in a browser not looked at) | 01:03 and again 06:52 with the final code: `python -m pen_hub.recorder_usb` on the Mac listed the pen's recordings, sent three whole with the Mac's sha256 equal to the pen's, answered a Range with 206 and the right hundred bytes, refused another name in `Host` with 403, and deleted two on the pen. |
| RA3 | Off over the phone's Wi-Fi | PARTIAL (the server serves from flash on the pen's own address; no phone has asked yet) | 01:03 to 01:04 and again 06:45 and 06:50: `rec-share-on` gave an address on `192.168.179.137`; from the pen itself the list, the file, a range, a HEAD and the page answered, a wrong token got 404, and the thirteenth connection was closed while twelve were held. Still needed: the owner's phone on the address the page shows, and how long one recording takes over the air. |
| RA4 | Bluetooth weighed | DONE (a conclusion, not a build) | `docs/research/recorder.md` section 6: BR/EDR only on a 1.5 Mbaud UART, no way for an iPhone, an app needed on Android; the hotspot is the road taken. |

**What the pen offered, read before anything was built (21:45 to 22:25 on 2026-12-14).** The USB
gadget is configfs `rockchip` in configuration `adb_mtp`; `mkdir` of `ecm.usb0`, `ncm.usb0`,
`rndis.gs0` and `eem.usb0` under its functions failed, so the cable carries adb only. adb in pieces
works: a 32 KB block cut with `dd` into `/tmp` and `adb pull`ed, one call each, ran at 614 to 632 KB/s
with 51 ms a block at 1 MB (22:10), 4 MB and 16 MB (26.7 s, 22:15), every sha256 equal to the pen's,
adbd alive after. `lame 3.100` turned six seconds of the microphone into 24,336 bytes. BusyBox
1.27.2 has no `httpd`. Port 80 was free. `hci0` is a Broadcom BR/EDR controller on `/dev/ttyS1` at
1,500,000 baud.

**Two faults that only the pen could show, both caught in RAM before a byte reached flash.**
00:17: a recording started through `adb shell` from RAM was dead five seconds later. 00:19: of three
sleepers left behind by one adb call, the plain one was dead when the call ended, the one ignoring
SIGHUP and the one under `setsid` were alive. Both ends of the pipeline and the room watchdog now
ignore the hangup (`4ea9045`); 00:22 the same test from RAM held five seconds and stopped with
`dur 5, bytes 21312`. 00:57: `sharehttpd` started from RAM listened on `127.0.0.1:18799` and never
accepted; its parent spun in state R. aarch64 has `ppoll` and no `poll`: the timeout is a timespec,
and the count of milliseconds went where the kernel wanted an address. Fixed in `5ce8cdf`; 00:59
`tools/pen_batch.sh check recorder-1` passed whole, from RAM:

```
syntax ok: recorder_once.sh
ELF ok: sharehttpd (16152 bytes, aarch64)
records on the pen: 13392 bytes in three seconds
sharehttpd answers on 127.0.0.1:18799: 200
sharehttpd serves the recording on http://192.168.179.137/325138/: 200
```

**On the pen's flash.** Before the write every file of `/userdata/vibewand/unified/` had the sha256 of
trunk `f99e451`, so nothing of another branch was there to lose. `recorder-1` was applied at 01:01:07
on 2026-12-15: 19 files verified, the four new ones among them. The stock app was then restarted
(pid 6166 to 963); its log shows `[pen-hub preload] pen server listening on 127.0.0.1:18791` and
nothing else new. Rollback, which leaves the recordings alone: `tools/pen_batch.sh rollback
recorder-1`.

**The cable (01:03).** With the bridge on the Mac at `http://127.0.0.1:8792/`:

```
api/list               200  {"ok": true, "count": 2, "total_bytes": 50832, "free": 514271232, ...}
api/file/<id>?dl=1     200  audio/mpeg, Accept-Ranges: bytes,
                            Content-Disposition: attachment; filename="20261215T010246.mp3", 33408 bytes
Mac sha256 of both     73a0545dea9cf52d... and 7021c15d9262f29b..., equal to the pen's
Range: bytes=100-199   206  Content-Range: bytes 100-199/33408, equal to the file's own bytes
HEAD api/file/<id>     200  Content-Length: 33408
POST api/delete        {"ok": true}, and the file gone on the pen; a missing id: unknown_id
```

`afinfo` on the Mac reads the file: one channel, 16000 Hz, 8.35 s.

**The pen's Wi-Fi address (01:03 to 01:04, asked from the pen itself).** `rec-share-on` answered
`{"ok":true,"share":{"on":true,"url":"http://192.168.179.137/305953/"}}`; `netstat` showed
`192.168.179.137:80` listening and nothing on any other address. The list, the file (200, 33,408
bytes, sha256 equal to the pen's), `Range: bytes=10-19` (206) and the page (200,
`text/html; charset=utf-8`) answered. A wrong token got 404 one second later. `rec-share-off`
closed the port.

**A second read of the whole diff (a review by another agent, 05:55 to 06:20) found ten defects; all
ten are fixed in `99424f6`.** The first would have stopped the owner at the first tap: the 录音 pill
sat inside the 查词典 tile's area, and in QML the later sibling takes the tap, so 录音 opened the
dictionary. The others: the chat and memo pages stopped every `arecord` on the pen, which ended a
recording without a word; a list on the computer did not show a recording the pen had died inside
until the page on the pen was opened once; `rec-start` answered `ok` for an `arecord` that could not
have the microphone; a stop tapped right after a recording ended by itself was answered
`not_recording`; a start could be tidied away by a delete in the first milliseconds; a transfer
nobody read held one of the twelve places; the token came from the clock and the pid; the bridge
answered any `Host`; and one byte was read past a string literal. A bridge that served a stale block
when a cut failed was found and fixed before that (`92cbeca`), and a stale pid file could no longer
stop a server (`c0298d1`, which also made the helper tell its own processes from a reused pid).

**One of them was measured, not argued.** A transfer nobody reads: on the Mac build, with the
socket's send timeout at thirty seconds, the child was still there at 60; with a poll before each
blocking write, the same (a socket that can take two kilobytes is writable, and a blocking write of
thirty-two waits for all of them). With the socket made non-blocking for the transfer and a deadline
of thirty seconds without a byte taken, the child gave up after 35.7 s, a ping was answered while it
was held, and the server then left by its idle rule. `tests/test_share_httpd.py` builds the wait at
two seconds and holds the server to it.

**Two sessions on one pen (06:00 to 06:50).** The hardened `recorder-1` was applied at 06:00:51 and
the reviewed one at 06:44:26. Seventeen seconds after the second, the launch session applied its own
`unified-1` (from `poteto/integration` at `807ae66`: its speech work, and the recorder's files as of
`92cbeca`, a merge of this branch from before the review). For those seventeen seconds my whole batch
had put six of that session's files back to trunk's; its apply restored them and put the recorder's
five back to before the review. `recorder-2` now holds the recorder's five files alone
(`recorder_once.sh`, `sharehttpd`, `RecorderPage.qml`, `CastleHome.qml`, `voice_once.sh`); `pen_cmd.sh`
is not among them because that session's copy already hands `rec-*` to the helper. It was applied at
06:49:55 with that session's nine files checked unchanged before and after. Its RAM pre-flight, at
06:48:53, recorded three seconds (15,408 bytes), found the pill lifted and the dispatcher's line, and
had the server answer on the loopback. Rollback, which touches nothing else:
`tools/pen_batch.sh rollback recorder-2`. Until that session merges this branch again, its next
`unified-1` puts the recorder's files on the pen back to `92cbeca`.

**The branch brought up to trunk (07:00 to 07:06).** Trunk `73056dd` was merged into
`poteto/recorder`: one conflict, `pen-unified/voice_once.sh`, where trunk stops the streamed speech
with `stop_speech.sh` and this branch stops only its own `arecord` in place of `killall`; both kept.
The batches were refilled from the merged sources, so `unified-1` on this branch is now trunk's
twenty-one entries with the recorder's five at their newest. `recorder-2` was applied again at
07:05:06 from it: four files unchanged, `voice_once.sh` on the pen now `67bce4937da6`, with
`stop_speech.sh` called and no `killall -q arecord`; the other session's eight files checked
unchanged. The pen holds trunk's `unified-1` and the recorder's five, and this branch holds trunk,
so merging it again brings only its own commits.

**With the final code on the pen.** 06:45:38 through the hook: `rec-start`, five seconds later `rec`
true, `rec-stop` `dur 5, bytes 18288`. 06:50, from the pen itself to `http://192.168.179.137/35798775/`
(the token now out of `/dev/urandom`): `api/ping` 200, the file 200 with 18,288 bytes and the pen's
own sha256, and at 06:45: a range 206 with the right bytes, a HEAD 200, the page 200, an unknown path
404, the thirteenth connection closed while twelve wrong tokens were held and the right one answered
200 once they were gone, and port 80 closed after `rec-share-off`. 06:52 over the cable with the
final bridge: three files in 0.17 to 0.22 s, all three sha256 equal to the pen's; `Host:
recorder.example` 403; two deletions. The stock app was restarted twice for the pages (06:44, 06:49)
and its log shows the hook listening and no QML error. One sample is left on the pen for the owner,
`20261215T010246.mp3`, 9 s.

**Not explained.** Between 06:03 and 06:07 `rec-share-on` answered `no_server` three times, from adb and
through the hook, while the launch session was testing speech on the pen. By 06:08 it answered again,
and nothing since, not under eight busy loops. The helper now waits for its server by the clock (five
seconds) and knows it by name when the pid file is lost; whether either was the cause is not known.

`uv run pytest` on `poteto/recorder`: 752 passed at 01:11, 757 after the first hardening, 772 with
the review's fixes, 773 with `recorder-2` (07:00 on 2026-12-15), 778 with trunk `73056dd` merged
in (07:03). `uv run ruff check` and `ruff format --check`: clean each time.

**In the trunk, and the pen reinstalled from it (10:56 to 11:48 on 2026-12-15).** On the owner's
word (“合回主线，之后把新系统重新安装到笔内”) `poteto/recorder` was fast-forwarded into
`poteto/next` and `poteto/integration`, which both stood at `73056dd`, the branch's merge base: no
conflict, no new commit, both at `b0dbf43`. On that trunk `uv run pytest` gave 778 passed in 402 s,
and `ruff check` and `ruff format --check` were clean. The scan before the push found none of the
four keys' first twelve characters in `git diff origin/main..poteto/next` (34 files, the largest
43.7 KB); the push at 11:05 was `73056dd..b0dbf43 poteto/next -> main`. GitHub's
`poteto/integration` stays at `931e832`. A `unified-1` from the trunk or from `poteto/integration`
now carries the recorder's newest files; `recorder-2` is for a pen that holds an older `unified-1`.

The pen had left the cable between 10:59 and 11:08, after someone used it from 10:51 on (the music
pages, AI 聊天 at 10:54, 识图朗读 at 10:57), and was back at 11:36:40. By then the music session had
applied its batch again, at 11:40:08 (`poteto/music-tools` `5bec8aa`: a home of two pages with the
plays on the second), and had restarted the stock app at 11:41. Three of its files are also the
trunk's to write: `CastleHome.qml`, `pen_cmd.sh` and `libqthook.so`. Their dispatcher and hook
carry the trunk's content plus the music room's own (compared line by line at `4a55aa7`, and
`5bec8aa` leaves them as they were); the home at `4a55aa7` was the trunk's plus the 音乐 pill, and
its rewrite in `5bec8aa` keeps the nine tiles and the 录音 pill with `z: 1`. So the trunk's
`unified-1` went on with those three kept. 11:44:21: the three copied into the pen's RAM. 11:44:21
to 11:44:40: the trunk's pre-flight in RAM, the syntax of nine scripts, two ELF files, a
three-second recording of 15,408 bytes, and the share server answering on the loopback and on
`http://192.168.179.137/20877788/`. 11:44:43: `apply unified-1` from `b0dbf43`, 21 files verified.
11:44:47: the three put back, each only after its hash was found to be what the trunk's batch had
just written. Before the write 18 of the trunk's 21 paths already held the trunk's bytes and the
other three the music session's; after it all 21 are byte for byte as before, and so are the 54
files under `unified/` without the QML cache. The stock app was restarted at 11:46:19 (25844 →
32255) after ninety seconds in which nobody touched the pen: the castle loaded (`CastleRoot.qmlc`
11:46:27, `CastleHome.qmlc` 11:46:28) and the log shows no QML error.

Through the hook from flash, 11:47: `rec-start`, `rec` true at three seconds, `rec-stop` `dur 3,
bytes 15408`; `rec-share-on` `http://192.168.179.137/27164536/`, `api/ping` ok, a file 200 with the
pen's own sha256, `rec-share-off`, port 80 closed; `rec-delete` with the bare id (the hook hands the
body to the helper; `id=` is the share API's form, and the helper refuses it as `unknown_id`)
removed the test recording and left the owner's `20261215T010246.mp3`. The music room answers:
`radio-state`, `vfx-state`, `GET /state/radio` 404. The pen holds the trunk's `unified-1` under the
music session's three shared files and its thirty-two others. The backups are the first ones, from
06:44 and 07:50; as no byte changed, there is nothing to roll back to.

**The recorder as a card of the home, and the rule for a child's screen (12:05 to 12:37 on
2026-12-15).** The owner: “把你的功能加到首页正常入口里，不要搞一个小按钮，点也点不到 … 这个笔是给孩子用
的，字按钮都要尽量大 … 以后新的功能不要搞个一丁点儿按钮”. The rule is in `AGENTS.md`, Product rules:
every word and every tappable thing as large as the screen allows; a new function is a regular tile
of the home, the size of the others, never a pill or a strip over a tile; where the grid is full,
the home gets a page; 16 px or more on the home and 14 in a page for words that name a thing or an
action, 44 px or more for anything tapped; nobody here has a finger, so a layout is verified only
after a person has tapped it. Three places for the recorder were offered (the first card of the
second page; a 2×3 grid of six on it; a tile of the first page in place of 朗读) and none was
chosen: the first was built. `CastleHome.qml`: the 34×15 pill is gone; the second page holds five
cards, 录音 first (98×64 at (8, 34), a red disc, the label 20 px), then 调音器 and 音乐工具箱 in cards
as narrow, and 变声魔法 and 城市电台 below at 150×64 as before, since at the height of a tile the
screen has no room for five of one width and no card is smaller than the first page's smallest
tile; the pager's buttons went from 16 to 24 wide, its arrows from 12 to 14 px, and it moved to x
106 to clear the moon. `tests/test_unified.py` holds the five cards to those floors, to the screen
and to each other, and runs the home's JavaScript under Node (a tap at (57, 66) opens
`RecorderPage.qml`, the gaps open nothing); `tests/test_recorder.py` holds the recorder's card to
the same floors and the home to no pill. `tools/pen_home_shot.sh` is new: the home drawn by the
pen's own Qt 5.9.4 off screen over the cable, beside stubs for the stock app's singletons, the
pictures back in 32 KB pieces. It printed nothing of its own, and its two pages are
`docs/evidence/2026-12-15T1236-home-recorder-card-page1.png` and `-page2.png` (the second: the red
disc and 录音 under it in the first card, three narrow cards in a row, the two wide ones below; the
first: no pill, the pager between 查词典 and the moon).

On the pen: 12:31:51 `check home-1` in RAM (the staged file `15b71791ccb4`, the five pages of the
second page on flash, the pager lifted); 12:32:52 `apply home-1`, one file verified, every other
file under `unified/` as it was (the two QML caches cleared); the home that was there,
`d980455abd52`, is backed up under `pen-hub-bak/home-1/`, and `tools/pen_batch.sh rollback home-1`
puts it back. Then a mistake: at 12:34:37 the restart step killed pid 17808, which was not the
wrapper's app. Another session had stopped the wrapper `/userdata/system/dicpen` (pid 25597, state
`T`) at about 12:33 and started the stock app by hand; the quiet checks see no such thing. Nothing
relaunches an app while the wrapper is stopped, so the screen stayed off until 12:36:00, when the
wrapper was resumed (`kill -CONT 25597`): it started the app (18250), which compiled the new home
(`CastleRoot.qmlc` and `CastleHome.qmlc` 12:36:07), logged `[pen-hub preload] load ->
…/CastleRoot.qml` and no QML error. `AGENTS.md`'s rule for the pen now says to look at who runs the
app first. Not done: a finger on the 录音 card and on the pager.
`uv run pytest` on `poteto/recorder-entry` with the trunk `4b50ba1` merged in: 1072 passed in
518 s; `ruff check` and `ruff format --check` clean.
## The pen's keys (2026-12-15, from 10:59)

The owner's word at 10:5x: “刚才试了 AI 聊天功能，里面居然不支持物理按键直接问问题，需要点一个非常小的虚拟按钮，这个逻辑不对，应该优先物理按钮。不止是这个功能，所有的功能都应该优先采用物理按钮”.

**What the pen has** (`evtest` on the pen, 11:0x, over USB):

| Device | Keys |
| --- | --- |
| `gpio-keys`, event3 | `KEY_CAMERA` (212): the tip switch, closed when the tip is pressed on paper |
| `adc-keys`, event2 | `KEY_ESC` (1), `KEY_VOLUMEDOWN` (114), `KEY_VOLUMEUP` (115), `KEY_NEXT` (407), `KEY_PREVIOUS` (412) |
| `rk8xx_pwrkey`, event0 | `KEY_POWER` (116) |
| `cst3xx`, event1 | the touch screen (panel axes 170 by 320, type B slots) |

**How the factory app routes them.** Not in QML: no factory page has a `Keys` handler. `DevManager` installs an event filter, reads `QKeyEvent::nativeScanCode`, and emits what its symbols name: `volUp()`, `volDown()`, `longVolUpPressed()`, `longVolUpReleased()`, `longVolDownPressed()`, `longVolDownReleased()`, with `setVolumeEnabled(bool)`; the factory main page shows its volume slider on `volUp` and `volDown` unless `PenSettings.showVolumeSlider` is false, and opens the dictionary page on `cameraOpened` when the page shown says `textScanEnabled`. The factory translation page talks through them: 音量加 speaks the target language and 音量减 the source, each held down (`0018c219.qml`, extracted with `scripts/extract_official.py`).

**Measured, with presses written to `/dev/input/event2`** (24-byte `input_event`s through `printf`; the pen has no `sendevent`) while the RAM copy of the single system ran with a test home that opened AI 聊天 eight seconds after it was up. 12:33 and 12:37, the pen on Wi-Fi `test1`:

| Press written | The factory app logged | Our page received |
| --- | --- | --- |
| 音量−, 0.12 s | `Key Press` 17.758, `Key Release` 17.895, `setvolumn` at 17.895 | `volDown` at 17.919 |
| 音量−, held 0.70 s | `Key Press` 20.443, `LongPress volDownKey` at 20.919 (476 ms after the press), `Key Release` 21.166, no `setvolumn` | `longVolDownPressed` 20.919, `longVolDownReleased` 21.167 |
| 音量−, held 1.50 s | `LongPress` 504 ms after the press | the same two |
| 音量+, 0.12 s | `Key Release` 29.911, `setvolumn:30` 29.920 | `volUp` 29.939 |
| `KEY_ESC`, `KEY_NEXT`, `KEY_PREVIOUS`, 0.10 s each | nothing | nothing (the page had no focus then) |

So a long press begins 0.48 s after the key goes down; a short press is announced, and steps the volume, only when it ends; a long press is never announced as a tap. In the 12:37 run the chat page asked a ready question on each tap and started and stopped its recording on each hold. `devManager.setVolumeEnabled(false)` does not keep the factory app from stepping the volume (two taps moved it from 30 to 0 and back), so the component puts the level back with `devManager.setVolume(level)` instead.

**Three things found on the way.** (1) `PenSettings` is not in scope in a component that does not import the factory settings directory: `VolumeKeys.qml` logged `ReferenceError: PenSettings is not defined` and neither took the keys nor acted on them until `import "qrc:/sogou/qmls/settings"` was added. (2) A page push stopped every app that had been started by hand while the panel was off: see the next paragraph. (3) A touch written to `/dev/input/event1` (type B slots, `BTN_TOUCH`) was not taken as a touch by Weston, so the pen could not be driven by touch from here.

**Every page push stopped the app that afternoon; Wi-Fi was not the cause.** From 12:42 every page push in the RAM copy stopped the app's main thread in a futex wait: AI 聊天, 录音笔, and a blank `Item` with one `Rectangle`; with the key component in the page or without; last with a copy of the pen's own installed files (52 files, no `VolumeKeys.qml`), which only got a timer in the castle to open a page: `SCREEN_ON` 13:24:40, the push at 13:24:49.199, `depth 2` at 13:24:284, then no QML line, no key press and no `Timer` until the instance was killed. The same pushes had worked at 12:33 and 12:37. At the time the pen's network was blamed for it (`RK_WIFI_State_DISCONNECTED` at 12:54:11, `SCANNING` since, a scan every six seconds from about 12:40) and the owner was told that opening a page off Wi-Fi was expected to stop the app. That was wrong, twice over. (1) The pen's panel was off from 12:41 on (weston's output disabled; see the recorder paragraph above), and every hung instance was one that had been started by hand with the wrapper stopped; one of the two is the cause, and which one was not separated, for no app is started by hand any more. (2) At 17:06, weston back since 14:37:31 and the pen still off Wi-Fi, the same blank page was pushed eight seconds after a start with the wrapper as the launcher and a RAM directory bind-mounted over `/userdata/vibewand/unified`: the probe's own line says `net=false`, the push took 40 ms (`PROBE push begin at 8.186`, `BLANK completed`, `PROBE push end at 8.226`), its heartbeat logged every second for half a minute, and the main thread sat in `poll`, where an idle app's does. `ttsManager.stop()`, which the factory stack calls on every depth change, returns at once on its own (13:26). The rule for a test on the pen, now in `AGENTS.md`: the wrapper stays the launcher (stop it, bind-mount, kill the app, resume it, read the panel's three files at the end); no app is started by hand. The pen came off the bind mount and the flash set again at 13:25 (55 files, no `VolumeKeys.qml`).

**What was built** (branch `poteto/buttons`, worktree `.worktrees/pen-hub-buttons`; the suite passes there with the speech model linked in). `pen-unified/VolumeKeys.qml` with `VolumeKeys.js` gives each of our pages the two keys: held down, talk; tapped, step; the volume the factory app stepped is put back at once; the factory volume slider stays away while the page is shown; the focus is requested after the stack has put the page in place, for a back key should one come as a key event. Pages: AI 聊天 (hold to talk, release to ask; a tap asks the next or the previous ready question and lights it), 语音速记 (hold, release to file), 录音笔 (hold or tap starts and stops), 识图朗读 (hold or tap takes the photo), 朗读 (a tap or a release reads the next or the previous text); every page's back pill and the back key share one `goBack()`. The chat page's talk button is 138 by 44; its ready question is one button, 44 high, that asks the question a tap on a key has brought there. The wrapper no longer starts the upstream `--watch-return` watcher beside the castle: it reads a volume key held three seconds, four taps, or the tip with 音量加 as “back to the old launcher”, and a child holding 音量减 to ask a five-second question would have landed there. The batch carries the two new files by itself (the music session's `make.sh` ships everything `pen-unified/` holds).

A new check parses every own QML file with the tree-sitter parser that `scripts/qml_syntax_check.sh` builds on this Mac, and it earned its place at once: the chat page had one brace too many after the edit, which the string checks did not see and the pen would have shown as a page that never loads.

**Not measured while the panel was off:** the volume put back after a tap, the slider kept away, the focus after the push, and every line of the README's table. What was measured in the real app afterwards is in the section "The three units in the real app" below. The branch is not merged.

**The pages changed that day, brought to the rule for a child's screen (17:20 to 17:55).** `AGENTS.md`
says a page built before the rule is brought up to it when it is next changed, and six were changed
that day: 识图朗读, AI 聊天, 语音速记, 朗读, 录音笔 and 对话翻译. Every word on them is 14 px or
more (the titles and the buttons 16), and every thing a finger can tap is 44 px high: the back
key's target is 56 by 44 with its pill as the picture, the reload's on 朗读 68 by 44, and the
lists on 朗读 are rows of 44 that scroll. AI 聊天 no longer shows four questions 20 px high: the
ready question a tap on a volume key brings is one button that asks it. 对话翻译 shows the pair
of languages as one button (中文 ＞ 英语) and the two keys as two buttons (音量减：说中文,
音量加：说英语), with what was said and what it is in the other language in a box between. The
recorder's button lost the words that did not fit it (开始录音（也可按音量键） was wider than
its 132 px at 17 px: the render showed it cut at both ends), and the key is named in the status
line instead. `tests/test_unified.py` holds the six pages to the floors (a tree of the file's
blocks: every `MouseArea` 44 high by itself or through what it fills, every `font.pixelSize` 14
or more). Drawn by the pen's Qt 5.9.4: `docs/evidence/2026-12-15T1750-rule-{chat,chat-idle,memo,
read,recorder,translate}.png`. Not verified by a finger.

## 对话翻译: our own page (2026-12-15, from 11:20)

The owner's word at 10:5x: “首页上的对话翻译功能，点进去是原厂，在当前网络下还是用不了”. The factory
page asks the home gateway (`api.zhiyin.sogou.com`, sent to 203 by `/etc/hosts`) and, before
anything else, checks `globalManager.netAvailable`, which probes that same gateway: away from
home it opens its “network” dialog and does nothing else. The castle's tile opened it
(`PenSettings.page_dialogue_trans`) because R4 was verified against the factory page at home.

**What was built** (branch `poteto/translate`, worktree `.worktrees/pen-hub-translate`, on top of
the keys branch). `pen-unified/TranslatePage.qml` is our page and the tile opens it. The keys
come first, in the factory page's own manner: 音量减 held down hears Chinese and answers in the
other language, 音量加 held down hears the other language and answers in Chinese; a tap on either
moves the other language on (英语, 日语, 法语); two buttons do the same for a finger.
`translate_once.sh` takes `tr-start` and `tr-stop` with the direction as the body (`zh>en`,
`en>zh`). At home the WAV goes to the hub's new `POST /api/pen/voice-translate?source=&target=`;
away from home the plan's recogniser hears it (`hear_once.sh`, which `voice_once.sh` uses since
too), GLM interprets with the gateway's interpreter prompt word for word, and the plan's voice
says it: `speak_once.sh` takes a language now (`en_female_allison_uranus_bigtts`,
`ja_female_minimi_uranus_bigtts`, `fr_female_fr_f47_uranus_bigtts`, else the Chinese voice), and
the pen's own voice, which has Chinese only, steps in for Chinese alone. The hub's
`POST /api/pen/translate` and `/api/pen/voice-translate` build the interpreter with the hub's
settings (the gateway's `revival.translate_zhiyin_text` reads the gateway's own), and answer
the gateway's failure sentence in the target language when the brain is down.

**Measured from the Mac, 2026-12-15.** The plan's 2.0 voice model has 250 voices in 20
languages (`en` 55, `zh` 91, `ja` 9, `fr` 4, …; the resource stays `seed-tts-2.0`, and the
older `_mars_bigtts` voices are refused as “mismatched with speaker related resource”); English,
Japanese and French each synthesised 2.4 to 3.2 s of sound in 0.7 to 2.4 s. Fed back to the
plan's recogniser: the English sentence came back word for word, the Japanese one as romaji
(“sim sim sen toshokan wa dokodesu.”), the French one wrong. So away from home the page hears
Chinese and English speech; Japanese and French are answers, not questions, there. GLM
(`glm-4.5-air`, the Anthropic Messages format, the helper's prompt) translated six pairs in 0.76 to
1.13 s, all right, and translated “把客厅的灯关掉” instead of doing it.

**Checked on this Mac:** `tests/e2e/test_pen_translate.py` (the two routes against the fake
Hermes and the fake ear) and the page and helper tests in `tests/test_unified.py`; the page
parses, is JavaScript 5 and uses no character the pen's font lacks. The whole suite on this
branch: 1099 passed, 2 failed in 8 min 53 s, and neither failure was in this unit: the radio's
dispatcher test counted the radio's name before the translation's recording stopped the radio
too (the test now counts four), and the recorder's timing test, which fails under load
(`tests/test_recorder.py::test_the_state_tells_whether_one_runs_for_how_long_and_what_is_filed`).
The radio's sound test flaked once in the same way and passed six times in a row after.

**Not measured on the pen at the time:** every line of it, while the panel was off (the keys
section above). The hub's routes are not on 203 yet either.

## 识图朗读: why three shots said 没有拍清楚 (2026-12-15, from 13:55)

The owner's word: “识图朗读连续拍了三张照片都提示拍不清”. Raw outputs:
`docs/evidence/2026-12-15T1405-camera-exposure-ramp.txt`.

**Two causes, both measured.** (1) The helper kept the sixth frame after the lamp went on, and
the sensor's exposure is not there yet: with the lamp on and the stream started at once, the
mean luma of the first frames is 6, 4, 4, 4, then 17, 34, 46, 37, 44, 49, 55, 65, and 63 and
steady from the twelfth frame on (two runs of 60 frames on the pen, 14:00). The sixth frame is
17 or 34, a third to a half of the settled 63: dark, on paper unreadable. The same happened to
`tools/pen_capture.sh` on 2026-12-13 (`led-on.png` is dark; its later frames were bright). (2)
GLM, shown a frame without text, answers 200 with an empty string (dark, blank: `content: "\n"`,
finish `stop`); the helper kept nothing of the frame, and called every such answer
“没有拍清楚”. GLM also thinks by default (90 characters of reasoning before the answer).

**What was built** (branch `poteto/capture-aim`, worktree `.worktrees/pen-hub-capture-aim`, on top
of the translation branch). `capture_once.sh` takes one pass of 21 frames (`tee`: the NV12
frames and a JPEG of each), keeps the last of both: the NV12 frame for the hub, the JPEG as
`/tmp/vibewand-capture-once/last.jpg` for GLM and for the page. It says what went wrong by its
cause: `too_dark` when the strip's mean luma is under 12 (“太暗了，看看镜头有没有被挡住”),
`empty` when the reader's answer is empty or 空 (GLM is told to answer 没有; the pen says
“没看到字，把笔尖贴住字再拍一次”), `camera_failed`, `hub_down`, `offline`. GLM is asked with
thinking off and 300 tokens, and a stalled link is tried once more on a new connection; the
whole helper stays under the page's 40 s (the hub's reading 12 s, GLM's 10 s and 15 s).
`CapturePage.qml` shows the shot, so that a person sees where the line has to lie; its three
targets for a finger are 44 high; a volume key, tapped or held, takes the shot.
`tools/pen_page_shot.sh` draws any one of our pages with the pen's Qt over the cable alone.

**Checked on this Mac:** seven capture tests in `tests/test_unified.py`, three of them the helper
itself with a camera, a hub and GLM that answer as told (the reading at home; GLM's request with
thinking off and the JPEG in it; the second connection after a stall; the three shapes of “no
text”; `offline`, `hub_down`, `too_dark`, `camera_failed`; the shot kept and the raw frames gone).

**Measured on the pen, off Wi-Fi:** the helper from RAM answers in 1 s and puts the lamp back
(14:12); the same through the hook of an app started by hand (14:38, 2 s, and the pen said
“现在没有网络，连不上大脑”); GLM, asked from the Mac with the pen's own settled shot and the new
prompt, answered `没有` in 0.8 s without reasoning. The page drawn by the pen's Qt 5.9.4 in three
states, with the shot: `docs/evidence/2026-12-15T1420-capture-page-{idle,read,empty}.png`.

**Not measured:** a frame of real printed text under the tip (N8 is still open: the camera shows
a strip, and no one has put paper under the pen for a shot), the hub's reading of a settled frame
on the pen, and GLM called from the pen: the pen has had no network since 12:54.

**A mistake of this session, corrected.** The script that started the app by hand for the hook
test matched the wrapper by the wrong field of `ps -ef`, so the wrapper was not stopped and
started a second app: two ran from 14:38 to 17:02, one of them without the local server. Both
were stopped at 17:02 and the wrapper started one (`/oem/bin/dicpen` 14514, the flash's
`pen_cmd.sh`, health `{"ok":true}`). An app started by hand also leaves the screen unable to
wake (another session found and cured that at 14:15): the app is to be restarted through its
wrapper and left there.

## The three units in the real app, and on the pen's flash (2026-12-15, 17:06 to 18:00)

All of it with the wrapper as the launcher and a RAM directory bind-mounted over
`/userdata/vibewand/unified/`; no app was started by hand again. The pen was on Wi-Fi `test1` again
from about 17:05 (the home hub 203 is not reachable from there; GLM and the plan are). Raw outputs:
`docs/evidence/2026-12-15T1800-three-units-in-the-app.txt`.

**A page push is fine off Wi-Fi.** 17:06, the pen still off Wi-Fi, a blank page pushed eight seconds
after a start: 40 ms, the probe's heartbeat every second after, the main thread in `poll`. The
keys section above says what was wrong with the afternoon's instances.

**The keys on the pages (17:27 to 17:46, four runs).** On AI 聊天, a tap of 音量− asks the next ready
question and a tap of 音量+ the previous one; the factory app steps the volume as a short press
ends (`setvolumn:0` in its log) and the key component puts it back at once (`setvolumn:30` in the
same millisecond), on every one of the nine taps of those runs. A hold begins talking 0.48 s after
the key goes down: `startRecording` ran at once, `voice-start` answered 0.44 s later, `arecord` was
running 0.75 s after the key went down (measured every 0.15 s: 0 0 0 0 0 1; it was 0.92 s while the
page still sent a stop-tts first), and on release `voice-ask` answered `no_speech` (the room was
silent) after 3.4 s. The ready questions were answered by GLM in 3.7 s and 4.0 s, and the page spoke
them. On 对话翻译 three taps of 音量+ were each announced and the volume put back, and a hold of
音量+ started `arecord` and `translate.wav`. On 识图朗读 a tap took a new shot each time (the
file's time moved to 17:32:41 and 17:35:30). After the page was popped, 420 ms later the key
component let go and the factory volume slider was back (`PenSettings.showVolumeSlider` true);
while a page of ours was shown it was false on every look.

**The helpers on that network, through the hook.** `capture`: `{"ok":true,"text":"6 979169
050352","error":"","source":"glm"}`, read by GLM from the pen's settled shot of whatever the pen lay
on, at 17:34:41 and again from flash at 17:57. `tr-start zh>en`: `arecord` and 76,044 bytes after
2.5 s; `tr-stop`: `no_speech`. `voice-ask`: `no_speech`. `ask` with 恐龙为什么会灭绝？: answered
three times, and `glm_failed` twice (17:43, 17:45) while the same question got HTTP 200 from the pen
a minute later, with and without the helper's tools: a refusal that passes. `ask_once.sh` tries once
more since (18:16:29, batch `ask-1`, one file; a test with a GLM that answers as told: one call when
it answers, two after a passing refusal, one after the key's own 401).

**A hook bug, found by a teardown and fixed.** 17:39:24, the app killed while a sentence was being
played: the next app logged `pen server: bind/listen on 127.0.0.1:18791 failed`, and until 17:41 the
pen had no local server, so every page would have said 拍照服务没有回应. The hook's listening socket
and every client socket were inherited by the helpers and by what they leave running. Both close on
exec now (`fcntl(F_SETFD, FD_CLOEXEC)`, `libqthook.so` f3a6ebe05db2); with it the server came up
after each of four restarts, one of them while a sentence was starting.

**On the pen's flash**, each after `check` passed, each with its backup under
`/userdata/vibewand/pen-hub-bak/` and `tools/pen_batch.sh rollback <name>` to undo it:
17:52:53 `hook-1` (1 file), 17:54:20 `keys-1` (8 files: the key component, the six pages and
the capture helper), 17:56:37 `translate-1` (7 files: our page, its helpers, the dispatcher and the
home that opens the tile), each followed by a restart through the wrapper (6 to 8 s, the castle
loaded, no QML problem, the panel on). From flash through the hook: `capture` read the same digits,
`tr-start` recorded 76,044 bytes, `tr-stop`, `voice-ask` `no_speech`, `ask` answered, `stop-tts`
`{"ok":true}`. 17:59 the wrapper: `/userdata/system/dicpen` and `/userdata/vibewand/dicpen`
replaced by a rename (785d8112a0a6, the backups in `pen-hub-bak/wrapper-1/`), the old wrapper and
what it ran stopped, `sg_launch.sh` started the new one: no `--watch-return` watcher runs any more,
so a volume key held for three seconds is only a long question. The home on the pen opens 对话翻译
on our page and still has the recorder's card.

**Three things of this session on the pen, set right.** (1) 14:38 to 17:02 two apps ran, as the
keys section says. (2) The afternoon's key probes left the pen's volume at 0; one tap of 音量+ on the
castle put it back to 30 at 17:33:44, and every later tap on a page of ours put it back by itself.
(3) The 17:39 restart above. The RAM of the pen holds what the runs staged (`/tmp/pen-hub-ram`,
`/tmp/probe-push`, `/tmp/pen-hub-preload`, the probe scripts); it goes at the next boot.

**Not measured:** a finger on any page; a back key (none of `KEY_ESC`, `KEY_NEXT`, `KEY_PREVIOUS`
reaches a page); a translation of real speech (the room was silent: `no_speech` each time); a frame
of real printed text under the tip (N8); the home hub's paths (away from home, and the routes are not
on 203 yet).

## The server (R8, server half + live checks)

All deploys and remote checks ran on 192.168.50.203 through Hermes with `scripts/hermes_run.py`. A run is
VERIFIED when the script arrived unchanged, by its own SHA-256, and its output came back with the right
SHA-256. The raw outputs are the `203-*.txt` files in `docs/evidence/`. Read the state of the server at any
time with `uv run python scripts/hermes_run.py script deploy/203/status.sh`.

**Deployed, 01:32:55.** `scripts/deploy_203.sh`: VERIFIED, 95.3 s. Release `3aea948f2f82`. The certificate set
was made there: root CA `VibeWand Local Revival Root CA`, valid to 2036-12-10, SHA-256 fingerprint
`29:F2:FF:AD:93:60:D5:29:E6:E6:E6:79:47:76:CA:4D:D6:9A:24:84:E6:BF:81:1D:D2:13:BD:67:C0:15:97:02`
(`docs/evidence/2026-12-14T0141-203-root-ca.txt`).

**They come back on their own, 01:35:47 to 01:36:44.** `deploy/203/restart_test.sh`, VERIFIED in 128.4 s
(`docs/evidence/2026-12-14T0136-203-restart-test.txt`). Both services were unloaded with `launchctl bootout`,
loaded again with `launchctl bootstrap`, and restarted with `launchctl kickstart -k`:

| Step | Ports of ours listening | hub `/healthz` | Gateway probe |
| --- | --- | --- | --- |
| before | 443, 80, 8766, 8780, 8783, 8790, and 8767 on UDP | `{"hermes": "ok"}` | 204 |
| after `bootout` | 0 | | |
| after `bootstrap` (01:36:16, hub pid 80777, gateway pid 80779) | all six, and 8767 on UDP | `{"hermes": "ok"}` | 204 |
| after `kickstart -k` (01:36:44, hub pid 80982, gateway pid 80990) | all six, and 8767 on UDP | `{"hermes": "ok"}` | 204 |

**Fourth deploy (200-char cap + random owner passphrase), 07:57 to 08:01.** `scripts/deploy_203.sh`: VERIFIED,
194.4 s, release `bc1ef54bb3a2`. Parent backend verified directly on `http://192.168.50.203:8790/` at 08:02–08:10:
- `GET /` (unauthenticated): HTTP 200 (login form).
- `POST /login` with generated passphrase: HTTP 303 -> `/words`.
- Authenticated pages: `/words` (200, 5,184 B), `/history` (200, 6,417 B), `/memos` (200, 4,306 B),
  `/readaloud` (200, 4,767 B), `/status` (200, 4,589 B: `笔 已连接，电量 100%`, `Hermes 正常`, `复活网关 运行中`).
- Live search: `/words?q=ove` returned `ove`; `/history?q=ev` returned matching entries.
- Exports: `/api/words/export.csv` (200, 246 B, contains synced pen words), `/api/words/export.xlsx` (200, 5,132 B),
  `/api/history/export.csv` (200, 868 B), `/api/history/export.xlsx` (200, 5,613 B), `/api/memos/export.csv` (200, 20 B),
  `/api/memos/export.xlsx` (200, 4,919 B).

**Fifth deploy (stateless translation fix), 08:10 to 08:12.** `scripts/deploy_203.sh`: VERIFIED, 144.1 s,
release `60906e5796b9`. Read-only status snapshot at 08:17:54 (`docs/evidence/2026-12-14T0816-203-status-live.txt`,
VERIFIED in 92.9 s):

```
release 60906e5796b9 2026-12-14 08:17:54
launchd: com.zhaoliang.pen-hub.hub pid=40850 last-exit=0
launchd: com.zhaoliang.pen-hub.gateway pid=40865 last-exit=0
tcp: *:443 *:80 *:8766 *:8780 *:8783 *:8790 udp: *:8767
hub /healthz: {"hermes": "ok"}
hub /api/status: {"pen_connected": true, "battery": 100}
hub / : HTTP 200
gateway probe: HTTP 204
gateway health: {"ok":true,...,"asr_backend":"sensevoice","llm_configured":true,"edge_tts_voice":"zh-CN-XiaoxiaoNeural",...}
```

**Live restart test on production release `60906e5796b9`, 08:33 to 08:34.** `deploy/203/restart_test.sh`,
VERIFIED in 252.4 s (`docs/evidence/2026-12-14T0826-203-restart-live.txt`):
- `bootout`: 0 ports listening.
- `bootstrap` (08:34:08): hub pid 49546, gateway pid 49548, all six TCP ports + UDP 8767, `/healthz` `{"hermes": "ok"}`, gateway probe HTTP 204.
- `kickstart -k` (08:34:36): hub pid 49743, gateway pid 49753, all six TCP ports + UDP 8767, `/healthz` `{"hermes": "ok"}`, gateway probe HTTP 204.
- Auto-reconnect verified 5 s later from LAN: `GET http://192.168.50.203:8790/api/status` -> `{"pen_connected": true, "battery": 100}`.

## The music plays (2026-12-15): on the pen's flash since 07:50, every verb and state read through the hook, the pages rendered off screen

**On the real pen, over the USB cable, from RAM until the batch is applied.** `tools/pen_batch.sh
check music-1` stages the 36 files of the batch in `/tmp/pen-batch/music-1/` and runs the engine
and every play's helper there with the microphone and the speaker. Its last complete run, at
07:39, ended with `PEN-BATCH-DONE` and `nothing of the plays is left running`. What it showed,
and what was found on the way:

| What | State | Evidence |
| --- | --- | --- |
| The engine starts on the pen | VERIFIED IN RAM | 00:30 and again 07:39: `pentools` (44,368 B with `ts`, static aarch64, no interpreter) answers `{"ok":true,"pentools":"0.2"}`; makes a tone (25,600 B); hears its own A2 `{"seq":20,"t":0.40,"on":1,"f":110.00,"midi":45.00,"note":"A2","cents":0,"clar":1.00,"rms":0.1334,"pk":0.343}`; reads a recording; hears its own metronome through `scope`; changes a voice (15,448 B); draws a scope; `arecord -t raw` feeds it (50 frames in 1.00 s); `aplay -t raw` plays. `selftest` finds its math right; A4 reads 440.00 Hz, 0 cents |
| Rates above 16 kHz | ACCEPTED BY THE PEN, NOT HEARD | 00:36: `aplay -t raw` plays a 0.3 s tone at 22050, 44100 and 48000 Hz, exit 0; `arecord -t raw -d 1` returns 88,200, 44,100 and 96,000 bytes. Nobody has heard whether the tone is clean; `audio.cfg` stays at 16000 |
| The microphone is one device | MEASURED ON THE PEN | 07:06, ten starts each way: a second `arecord` while one holds the device fails in 33 ms (`Device or resource busy`); a recorder told to end is gone after 121 to 143 ms, and a start after that gives its first frame in 174 to 228 ms (5 of 5); started while another is still closing it fails (2 of 5); a capture opened while the speaker sounds gets its first frame in 216 ms |
| Capture and playback at once | VERIFIED IN RAM | Three pre-flights (07:08, 07:30, 07:39): the voice changer records 1.72 s while the speaker plays a 1.2 s tone at half volume, and `pentools level` reads the take at 0.021 to 0.022 of full scale (−33 dBFS), so the drone's 跟唱 has what it needs |
| The tuner | VERIFIED IN RAM | `tuner-start` answers `{"ok":true,"mode":"guitar","tuning":"std"}` and the meter has written frame 18 at 0.36 s; `tuner-stop` `{"ok":true}`; `tuner-tone` plays an A2 that rings. The first run (07:04) said `meter_failed`: the helper looked for the engine on flash while it was staged in RAM; it now finds it beside itself |
| The voice changer | VERIFIED IN RAM | `vfx-start 2` → `{"ok":true,"state":"recording","char":2}`; `vfx-stop` → `{"ok":true,"state":"playing","char":2,"dur":1.72,"ready":1}`; `vfx-cleanup` → `{"ok":true,"state":"idle"}` |
| OCTAVE | VERIFIED IN RAM | `octave-start {"tool":"metro","bpm":120}` → `{"ok":true,"t0":…}` and `octave-metro.json` holds `{"seq":1,"beat":1,"bar":1,"beats":4,"sub":1,"bpm":120.0,"t":0.500}`; `octave-stop` `{"ok":true}`; `octave-db` keeps `home_last` and reads it back (`{"ok":true,"values":{"home_last":"beat"}}`: the pen's `sqlite3` has the JSON functions) |
| The radio, a transport stream | VERIFIED IN RAM | `radio-start nat-01` (中国之声): playing after 1.9 s, the scope sees sound (`"on":1,"f":120.00…`), `radio-stop` leaves nothing |
| The radio, bare AAC | VERIFIED IN RAM | `radio-start sh-04` (动感101): playing after 2.0 s (`"rms":0.2630`), stop leaves nothing |
| `GET /state` and the stock app under a 12 Hz poll | VERIFIED ON FLASH | 07:59, with the stock app restarted on the new hook (pid 12011): 200 reads of `/state/tuner` at 12 Hz while the meter ran, p50 1.9 ms, p95 2.7 ms, max 6.9 ms (the contract asks for p95 under 30 ms); a read of a name that has no file is 404 with `no_state`; the stock app took 12.9 % of a core under the poll (about 17 % idle before), the meter's `pentools` 25 % |
| The pages on the pen | RENDERED OFF SCREEN, NOT TOUCHED | 08:04: the pen's own `qmlscene` (Qt 5.9.4, software renderer, off screen) loaded all 17 music pages beside stubs for the stock app's singletons, with the pen's font: every one made a 320×170 picture (`docs/evidence/2026-12-15T0810-music-<page>.png`, one a page). What it found: the hold page called `setLineDash`, which the Qt 5.9 canvas does not have (the target line is dashed by hand now); the range page said `undefined 个半音` before a test (now `--`); the settings page's help ran off its box (two lines now). What it cannot show: a tap, the stock page stack, and the stock app's own rendering on the GPU |

**Why the radio took the morning.** Three things, each found on the pen and nowhere else:
1. `audioresample` refuses `format=S16_LE`; the name is `S16LE` (06:02).
2. The pen's GStreamer is 1.14.4, and its `tsdemux` cannot demux a transport stream that
   carries no clock references: the CNR and the Beijing stations are ones (0 packets with a PCR
   flag in 1,340, the same in all ten), and `decodebin` ends with `All streams finished without
   buffers` or `Your GStreamer installation is missing a plug-in`. `ffmpeg` on the Mac does not
   mind, so the radio's tests on the Mac could not see it. `pentools ts` now takes the packets
   apart before the decoder (a real CNR segment of 10 s: 469 AAC frames, all in step); the
   Shanghai, Guangzhou and Shenzhen streams are bare AAC already and pass through it.
3. The radio's supervisor asked whether a member was alive with `[ -s /proc/<pid>/cmdline ]`, and
   a `/proc` file reads but has the size 0: every live process read as dead, the chain was stopped
   each second and declared failed after three starts. It reads the state letter in
   `/proc/<pid>/stat` now. On the Mac there is no `/proc`, so the check was skipped.

Also measured: the pen's Wi-Fi fetched the CNR playlist (235 B) in 0.46 s and one segment
(252,672 B) at 366 KB/s; with the radio playing, `gst-launch` took 29 % of a core and the scope
22 to 28 %; `gst-inspect-1.0` finds decodebin, tsdemux, tsparse, aacparse, faad, qtdemux,
mpegaudioparse, mpg123audiodec, vorbisdec, alsasink, fdsrc, fdsink, queue2, tee, audioconvert and
audioresample on the pen.

**What the plays do to each other.** The microphone is one device and the hook answers one
request at a time, and each play's stop verb answers once nothing of it runs, so a page that
leaves and a page that opens hand the microphone over. A play still ends `arecord` and `aplay`
by name when it starts, as the stock speech does: a recording of the recorder that runs in the
background is ended by it. None of the plays ends the engine by name any more (a `pentools` is
also another play's tracker). The recorder branch has made the stock speech stop only its own
recorder; the plays should follow.

**On the pen's flash.** `music-1` was applied three times over the USB cable, each time 36 files
verified by sha256 after the write, with nothing else on the pen changed:
- 07:50:20, the first apply. Before it, the pen's three shared files had the hashes the branch
  expects (`CastleHome.qml` the recorder branch's newest, `pen_cmd.sh` and `libqthook.so` the
  trunk's 73056dd), the newest directories under `/userdata/vibewand/pen-hub-bak/` were the other
  sessions' (`unified-1` 06:44, `recorder-2` 06:49), and no other adb client was running.
- 07:58, after the hook's fix. Through the hook from flash every verb of the four plays answered
  and every state file read, except that `GET /state/<name>` said `no_state` for every file,
  one made by hand included: a diagnostic build of the hook printed
  `path=/tmp/vibewand-pen-cmd/robe.json fd=-1`. The hook counted twelve letters in `GET /state/`,
  which has eleven, and took the name's first letter off. It counts the prefix now
  (`text_len`), and `tests/test_unified.py` holds the fact; nothing on this Mac runs the hook's
  server, so only the pen could show it.
- 08:13:55, with the three corrected OCTAVE pages (QML files are read when a page opens; the
  app was not restarted for them).

Backups of the three files that existed are in `/userdata/vibewand/pen-hub-bak/music-1/` on the
pen and in `sogou-wand/pen-backups/music-1/` on the Mac, both from the first apply.
Rollback, one command: `tools/pen_batch.sh rollback music-1` (it puts the castle home, the
dispatcher and the trunk's hook back and takes the music room's 33 files away; the recorder and
the speech stay). After the hook changes the stock app must be restarted to load it: kill the
pid of `/oem/bin/dicpen`; the wrapper starts it again in under a second (pid 2395 → 1387 →
12011), and `stock_dicpen.log` shows `[pen-hub preload] pen server listening on 127.0.0.1:18791`.

**The home's second page (2026-12-15, after 11:00).** The owner's word: no separate 音乐
entry; the home itself turns pages, and the four plays stand on it. `CastleHome.qml` now holds
two pages under one status strip: the castle's nine tiles, then the four plays in their cards.
One area takes every touch that reaches the tiles: a finger that moves less than 12 pixels is
a tap on the tile under it, one that moves more carries the pages and lets go after 40 turns
the page, and past the first or the last page it meets a third of its way. A pager at the top
(back, two dots, forward) does the same with a tap. `CastleMusic.qml` is gone from the branch.
`tests/test_unified.py` runs the home's `press`, `move`, `release`, `cancel`, `goTo` and `open`
under Node against a stock page stack that records (a tap opens the tile, the thresholds hold,
resistance at both ends, the gap between two cards opens nothing) and checks that the pager
and the recorder's pill lie above the area of the drag. On this Mac the three states rendered
off screen with Qt 6 and its own fonts: page one, page two, and a drag 80 pixels along.

**On the pen since 11:40:07.** Before the apply: the pen had been off the cable from about 08:30
to 11:38, the newest directory under `/userdata/vibewand/pen-hub-bak/` was still `music-1` of
07:57, and the three shared files had the hashes the branch had applied at 08:13. The pre-flight
passed at 11:39 (the microphone heard the speaker's tone at 0.002 of full scale this time, 0.021
at 07:08; the radio took 3.7 s and 7.1 s to play, 1.9 and 2.0 at 07:39). `music-1` was applied
with 35 files, each verified; `CastleMusic.qml`, left by the 07:50 apply and nobody's now, was
removed by hand; the stock app was restarted (pid 10363 to 25844) and its hook answers. The
pen's own Qt 5.9.4 rendered the two pages and a drag 80 pixels along off screen without one
message (`docs/evidence/2026-12-15T1145-home-page1.png`, `-page2.png` and `-drag.png`: page one with the pager between the
recorder's pill and the clock, page two, and the drag). Not done by a human: a swipe on the real
screen, a tap on the pager or a dot, the stock page stack coming back to the page shown.

**In the trunk, and the pen reinstalled from it (12:00 to 12:19 on 2026-12-15).** On the owner's
word (“我需要笔上是主干，把所有没合并的已完成的功能都合入主干”) `poteto/music-tools` was
merged into `poteto/next` (`50553ee`), the one feature branch that was not in the trunk;
`git branch --no-merged poteto/next` had listed it and the four play branches it carries, and
every other branch was in the trunk already. One conflict, `README.md`: both sections kept.
The merge took the trunk's newer `voice_once.sh` and `recorder_once.sh` and the music's
`CastleHome.qml`, `pen_cmd.sh` and `libqthook.so`; the four batches were filled again from the
trunk (`unified-1` 53 lines, `recorder-1`, `recorder-2`, `music-1` 35). The evidence of the
pages is twenty pictures now, one a page, in place of six large sheets. On the trunk `uv run
pytest` gave 1,070 passed and two radio tests red in a full run that shared the Mac with four
other pytest processes (load 5 to 6); with their file alone they gave 34 passed in 177 s. ruff
and its formatter clean. The scan before the push found none of the key files' tokens in what
would go (five tokens of the launch log matched, all file and property names); the largest file
added is `tests/test_octave.py` at 50 KB. The push of 73 commits failed once with `HTTP 400`
and `the remote end hung up unexpectedly` through the proxy, and went through with the pack
sent whole over HTTP/1.1 (`-c http.postBuffer=1048576000 -c http.version=HTTP/1.1`): at
about 12:21 `8b91914..8072949 poteto/next -> main`, and the note of it as `82dbe04`.

The pen before: the trunk's `b0dbf43` with the music session's files on top (the recorder
session had applied the trunk's `unified-1` at 11:44:43 and kept the music's three), and 53 of
the 53 paths of the trunk's new batch already byte for byte as the trunk had them. No other
adb client; the newest directory under `/userdata/vibewand/pen-hub-bak/` still `music-1` of
07:57; nothing sounding. 12:17: the trunk's pre-flight from RAM, all of it (the syntax of
eighteen scripts, three binaries, the recorder's three-second recording of 15,408 bytes and
the share server on the loopback and on `http://192.168.179.137/46175396/`, the engine, the
tuner, the voice changer with the microphone hearing the speaker at 0.003, OCTAVE's metronome
and settings, the radio at 1.9 s for 中国之声 and 1.9 s for 动感101, nothing left running). A
first attempt had stopped before its first line and was run again; the two that followed
passed. 12:18:26: `apply unified-1` from the trunk, 53 files verified, backups kept from the
first day under `unified-1`. After it 53 of 53 are the trunk's bytes, and besides them only
`PenKit.jsc` (Qt's cache), `radio-prefs.json` and `radio-recent.json` (the radio's own, written
when it was used). The stock app (pid 32255, since 11:46) was not restarted: nothing it loads
had changed. Through the hook: `health`, `tuner-start` and a state frame at 0.60 s, `tuner-stop`,
`rec-state`, `radio-state`, an unknown verb refused; no QML error in the log.

**What the other sessions should know.** Since `50553ee` the trunk holds the music plays, and
`poteto/integration` does not (it stands at `b0dbf43`): a `unified-1` applied from
`poteto/integration`, or from any branch cut before `50553ee`, would take the home's second
page, the play lines and `GET /state` off the pen again, as one took the recorder's pill off at
06:44. Merge the trunk into the branch first, or apply from the trunk.

**Still not seen by a human.** A tap on any page; the stock page stack pushing and popping the
music pages; the stock app's GPU rendering of them; the sound as heard (that the microphone
hears the speaker is a number, not an ear); the tuner against a real guitar.

The rows below were measured on the development Mac with the engine built for the Mac from the pen's
sources (`tests/conftest.py`, fixture `pentools_host`). The engine is the same code; they are not
evidence about the pen's microphone, speaker or clock.

| What | State | What holds now |
| --- | --- | --- |
| Pitch | MEASURED ON THE MAC | Nine tones from E2 to E6, three with the first harmonic weaker than the second, all named right within three cents; detuned tones read to within two cents of −45, −20, +20 and +49; silence, white noise and a tone at −48 dBFS stay off; a melody of three notes is followed |
| Sound | MEASURED ON THE MAC | Every timbre plays its note within six cents (twelve for string and tanpura, which are a few voices a few cents apart by design); a plucked guitar rings 3.5 s; a chord is as loud as one note; a strum staggers its strings; a scale goes up and back down to the tonic; `seq` plays four events of JSON |
| The metronome | MEASURED ON THE MAC | At 20, 60, 100, 120, 208 and 300 to the minute, in 2/4, 3/4, 4/4, 6/8 and 7/8, every tick lands within one sample of its place; a tempo or bar in the control file starts at the next beat; `stop=1` fades out in 60 ms; paced, 1.2 s of sound takes at least 0.7 s of wall time |
| The voices | MEASURED ON THE MAC | Thirteen voices, each at RMS 3000 of 32767 with a peak under 0.9; the squeaky one is 1.45 times shorter and its formant 1.45 times higher, the deep one 0.62; the duck flutters at 24 Hz; the handset band ends by 3.3 kHz; a header whose sizes lie (a recorder that was stopped) is read to the end of the file |
| The long tone and the range | MEASURED ON THE MAC | A steady tone scores 100 from two seconds on; a vibrato of 5, 6.5 or 7 Hz is reported to a quarter of a Hz and leaves 99; a slide of 30 cents over four seconds reads 450 cents a minute and scores 49; a wander at 1 Hz is 26 cents of wobble and 62; under two seconds is not judged; breath is not a note. A chromatic climb from A2 registers each semitone held 0.45 s, none held 0.12 s, and names 男高音 |
| The scope | MEASURED ON THE MAC | 25 frames a second; a sine of 0.5 reads −9.4 dBFS; onsets are counted at the start and after a pause and not inside a steady tone; ten major and minor triads are named right; the bands fall away in 180 ms |

`uv run pytest` on this branch at 08:23: 1,058 passed, ruff and its formatter clean; at
11:36 with the two-page home: 1,057 passed and one flake under a load of 7 to 12 (a voice
changer test that waits five seconds for the helper; it passes alone three times in three and
with its file's other 53). One of the recorder's tests, `test_the_state_tells_whether_one_runs_for_how_long_and_what_is_filed`,
failed once in a full run under load (07:49) and passed alone, with its file (21 of 21) and in the
last two full runs: it measures seconds against the clock.

## The spell home and its melody (2026-12-15 12:05 to 13:55): three looks drawn by the pen's own Qt, the owner to pick; nothing on flash

**Three looks, one home.** The owner found the castle home ugly and childish and asked for a refined look
with a spell of an icon on every button (2026-12-15, about 12:00). The home was rebuilt on
`poteto/ui-spells`: the same nine tiles, the four plays and the recorder's card, the same gestures and
places, and a sigil for each function, drawn by `scripts/build_spell_assets.py` into
`pen-ui/assets/spells/<look>/`. Three looks share the tiles and differ in ink, glow, frame and ground:
`night` (星空金线), `glass` (哥特彩窗) and `letter` (羊皮纸墨线). Each was drawn from the pen's RAM by its own
Qt 5.9.4 with its own fonts (`tools/ui_preview/render_pen.sh`, about 5 s a picture, no QML error):
`docs/evidence/2026-12-15T1245-pen-night-p0.png`, `2026-12-15T1245-pen-glass-p0.png`,
`2026-12-15T1245-pen-letter-p0.png` and `2026-12-15T1245-pen-night-p1.png` (the second page). Shown to the
owner at 13:00 with a question; **no pick yet at 13:55, so none of it is on the pen.** The labels that name
a function are 16 pixels or more, as the product rule of that day asks.

**The melody starts with the home and runs to its end on the pen.** 13:51 and 13:53, from RAM
(`tools/ui_preview/chime_pen.sh`, `docs/evidence/2026-12-15T1353-home-chime-probe.txt`): the staged home
carries `Audio { id: chime }` and `Component.onCompleted: chime.play()`; the probe found the element in
`loader.item.data` (an Audio is no Item, so `children` does not list it), and it read playbackState 1,
status 6, error 0 at once, and playbackState 0, status 7 (end of media) 9.50 s after the first sample for
the 9.665 s file. The file itself and its first probe are the background worker's:
`docs/evidence/2026-12-15T1309-boot-chime-probe.txt` (the pen's QtMultimedia decodes it with
`mpg123audiodec0`; the speaker ran 10.1 to 10.6 s in the one run at 20 % volume).

**Not verified.** The owner's pick. Loudness: the pen's volume was 0 all afternoon (the stock app logs
`setvolumn:0` after each start; whether that is the owner's setting or another session's volume-key test was
not checked, and it was left as found), so nobody has heard the melody. Playback inside the stock app (only
`qmlscene` was probed), a cold boot, and a tap on any tile by a finger.

## The home as a gilded object (2026-12-15 14:10 to 15:05): the three looks rejected, this one drawn by the pen's own Qt; nothing on flash

**The three looks were not refined enough.** At 14:09 the owner wrote “还是太丑了，需要非常的精致，你参考一下原著的物料”.
The stuff of the films' graphic design was read for what it does (MinaLima's Diagon
Alley shopfronts and poster wall: deep saturated grounds, very fine gold ornament,
warm light against cool dark, letterspaced serif names): the home was redrawn as a
gilded object on midnight blue by `scripts/build_home_art.py`, and the three looks,
with `scripts/build_spell_assets.py`, are gone (f1dffd9).

**What the pen's Qt 5.9.4 draws from RAM** (`tools/ui_preview/render_pen.sh`, about 7 s a
picture, no QML error): `docs/evidence/2026-12-15T1500-pen-home-p1.png` (the first page:
a double gold rule with a scroll at each corner, a soft light from the top, three beaded
medallions lit in amber, sapphire and emerald, six sigils in their own light, the names
baked in gold at 16 pixels), `2026-12-15T1500-pen-home-p2.png` (the second page: five
cards of dark glass in a double rule, the recorder first) and
`2026-12-15T1500-pen-home-pressed.png` (a finger resting on 查词典: its ring lights and a
breath of gold round it). The sheets of three times that size are under `docs/design/home/`
(ignored by git).

**Pre-flight from the pen's RAM, 15:02:** `tools/pen_batch.sh check home-1` passed: 63
files arrived flat in `/tmp/pen-batch/home-1` with their hashes (58 pictures, the home and
its three parts, the melody of 38,661 bytes), the five pages of the second page on flash.
**Nothing of this is on the pen: the owner has not seen it yet.**

**Not verified.** The owner's eye. A tap by a finger. The melody heard (the pen's volume
stayed at 0 all afternoon).

## The home on four pages, a card says no more than its name (2026-12-15 17:14 to 17:53): approved in style, laid out again; nothing on flash

**The owner's words.** 17:14: “这版本可以，但是很多文字截断了，允许排列宽松点，不一定一个界面一大堆按钮”;
17:30: “不需要加说明，没啥需要说明的”. What was cut: in the two-page gilt home the names of the bottom
row lay on the frame's corner scroll and its bottom rule, the battery read against the top-right scroll, and
音乐工具箱 filled its 98-pixel card to the rule on both sides (read at six times on the pen's render).

**Four pages, three or four cards on each** (58d8670): 学习 (查词典, 对话翻译, 识图朗读 as tall cards of
96×124), 说与听 (AI 聊天, 语音速记, 朗读, 录音 as wide cards of 148×58), 记录与设置 (生词本, 历史记录, 设置)
and 音乐 (the four plays). A card is a plate of dark glass in a double gold rule with a medallion and its
name, in twenty or sixteen pixels, and nothing else. The name of the page stands at the left of the header;
the pager with four diamonds sits at the foot. `tests/test_unified.py` states the fourteen hit boxes: each at
least 95×44, inside the screen, clear of the frame's scrolls, over no other card of its page; that no name is
wider than the room its card gives it; and the taps and drags of all four pages under Node (38 passed).

**Drawn by the pen's own Qt from RAM** (`tools/ui_preview/render_pen.sh`, no QML error):
`docs/evidence/2026-12-15T1741-pen-home-p1.png` to `-p4.png`, and `-pressed.png` (a finger on 查词典: its
plate lights and a breath of gold rounds the medallion). Sheets of three times the size, stacked, are under
`docs/design/home/` (ignored by git).

**Pre-flight from the pen's RAM, 17:52:** `tools/pen_batch.sh check home-1` passed: 63 files arrived flat
with their hashes (59 pictures, the home and its two parts, the melody of 38,661 bytes); the five pages our
own cards open are on flash. **Nothing of it is on the pen: the owner has not seen the four pages yet.**

**Not verified.** The owner's eye on these pages. A tap by a finger on any of them. The melody heard (the
pen's volume was 0 all afternoon).

## R2's home on the pen's flash (2026-12-15 18:14): four pages of gilt cards, the melody heard; everything merged, 1118 tests green before the last two small merges

**The owner said 可以 at 17:46 and asked for the other branches and the trunk to come in and be
pushed as one.** `poteto/next` (f0385ad) and `poteto/capture-aim` (which holds `poteto/translate` and
`poteto/buttons`) were merged into `poteto/ui-spells`: the side keys on every own page, 对话翻译 as
our own page, the capture page that waits for the exposure, the hook whose sockets close on exec.
After the last two small merges (capture-aim's narrow batches and restart tool, the batches
refilled) the whole suite passed: 1121 in 8 min 32 s on this Mac at 18:17.
Two things met and were set: the home keeps its four pages and 对话翻译 opens `TranslatePage.qml`;
`tests/test_recorder.py` had lost, on the branches' side, the review's whole-second assertion (on
capture-aim's own tree the state test failed three times in five) and has it back. The full suite on
the merge: 1118 passed and those two, then green (103 in the three home, chime and recorder files,
six runs of the recorder's; the full run after the last small merge is recorded below it in this log).

**The pen's flash had everything else already** (capture-aim's session: `hook-1`, `keys-1`,
`translate-1` and the wrapper between 17:52 and 17:59; the pen's hook and wrapper are this branch's
bytes), so `home-1` alone brought it to the merged state: 63 files, `check` in RAM at 18:13, applied
at 18:14:29 and verified one by one. `tools/pen_restart.sh` restarted the app through its wrapper in
7 s: `CastleRoot.qml` loaded, no QML problem, the panel on; the speaker read `RUNNING` from 112837 to
112848 of the pen's uptime, 10.7 s for the 9.665 s file, with the volume at 30. On flash, read back:
`CastleHome.qml` 60faf7dee5e8, `HomeTile.qml` 805661024099, `SpellLook.js` db29000fec69,
`boot-chime.mp3` dfdb83bc2390, 59 pictures. `docs/evidence/2026-12-15T1814-home-on-flash.txt`.
Rollback: `tools/pen_batch.sh rollback home-1`.

**Not verified.** A finger on the pen: the swipe between the four pages, a diamond of the pager, a
tap on each of the fourteen cards, and an ear on the melody. The owner has the pen for that.

## 音色: the voice chosen in 设置, on the pen's flash (2026-12-16 14:35 to 16:12)

The owner (14:28): “使用火山 tts，可以切换音效吗，现在这个音效不好听。能不能设置里加一个音效选择功能”.
Until then the plan's voice was one speaker named in `speak_once.sh`, 高冷御姐.

**What was built** (branch `poteto/voice`, worktree `.worktrees/pen-hub-voice`; batch `voices-1`, seven files).
`voices.json` names ten Chinese voices of the plan's 2.0 model and the default. `voices_once.sh` has two
verbs: `voices` gives the page the list and the voice in use; `voices-pick` takes a speaker id, saves it to
`/userdata/vibewand/voice.json` and plays a sample in it by the plan's voice alone (`SPEAK_PLAN_ONLY=1`: the
pen's own voice never stands in for a voice being judged), answering as soon as the first sound has come.
`speak_once.sh` asks the plan for the saved voice for every Chinese answer, reading and translation, at home
and away; a name of any other shape falls back to the default. English, Japanese and French keep theirs.
`VoicesPage.qml` is the page: the voices four on a page, two on a row, each tile 148 by 44 with the name at
16 px, in pages like the home's (a drag turns them, the pager at the foot says how many there are); a tap
makes a voice the pen's and plays it, the last one tapped is the one in use, and a tap on a volume key
steps through them and brings their page into the window. (The page went to the pen first as a grid that
showed four tiles and said nothing of the six under the fold; see the second round below.)
`SettingsVoiceRow.qml` stands beside the page stack in `CastleRoot.qml` and gives the factory 设置 page
its 音色 cell when that page is shown: one row more in the page's own model at index 2 (above the factory's
声音), with an id the factory's `pushSettingsPage` does not know, and one transparent area in the grid's
content item over that row's cell. Nothing of the factory page, the hook or the home is changed.

**Measured.** From the Mac, 22 of 23 candidate voices synthesised through the plan (17 characters in 3.0 to 4.8 s
of sound, about 1 s each); the twenty-third was a TLS connection that failed, not a refusal. On the pen's
own Qt 5.9.4, in RAM: a QML function cannot be reassigned; a delegate swapped for a wrapper loses the
model's names inside a Loader; there is no `itemAtIndex`; a view gives every row it makes the height 1.
Two things were caught before flash by looking: the page's first picture had one column (the grid was 304
wide over cells of 156), and in the real app all fourteen factory rows stood at height 1 and were made
*after* the area, so a tap would have reached the factory row underneath: the area is 2 high since.
In the real app on a RAM copy the settings model showed 14 rows with 音色 at 2, the area at (0, 60),
156 by 56, and the row's own `open()` put the page of voices on the stack; a pick there saved the voice
now named 温柔女声. On flash from 15:24:26: `POST /voices` answers the ten; `voices-pick` answered
`heard:true` in 1.31 s (儿童绘本) and 1.61 s (温柔女声); an ordinary answer, traced, asked the plan for the
saved voice; an id that is not one of the list is refused and changes nothing. Evidence and the three
pictures: `docs/evidence/2026-12-16T1530-voices-on-the-pen.txt`. Backups `pen-hub-bak/voices-1` on the pen
and `sogou-wand/pen-backups/voices-1` on the Mac; rollback `tools/pen_batch.sh rollback voices-1`.

**The second round (15:45 to 16:12).** The owner, of the page on the pen: “温柔妈妈也太扯了，改成温柔女声。
一共就四种音效吗”. The grid was 98 high over cells of 48, so the third row's tile began exactly at the
clip: four tiles showed and nothing said there were six more. So: the voices are named by what they are
(温柔女声, 开朗女声, 爽快女声, 高冷女声, 温暖男声; the plan's own names were 温柔妈妈, 开朗姐姐, 爽快思思,
高冷御姐, 温暖阿虎), and the page works as the home does: one area takes the tiles' touches, a drag of 40
pixels turns the page, the pager at the foot has a diamond for each of the three pages and keys 44 high.
In the real app on a RAM copy, the page's own gesture functions fed with a finger's coordinates: the four
places of each page held the right voices, the gaps and the two empty places of the last page held nothing,
a press lit its tile and the release picked it, a 60-pixel drag turned the page, a turn past the last page
met resistance; the pager's glyphs read by colour in the pictures were right on every page; 0 QML problems.
Batch `voices-2` (the page and the list) went to flash at 16:00:42 and was read back. Three of thirteen
samples that day stalled before their first byte on the pen's Wi-Fi while the next connection answered in
under two seconds, so `voices_once.sh` asks once more when no sound has come in six seconds (batch
`voices-3`, 16:09:45; on flash after it, samples heard in 1.35 s and 2.22 s). One slip is on record: the
pre-flight of `voices-3` failed on a wrong pattern of its own and the apply that followed in the same
command was not tied to its success; the pattern was corrected and the check passed on the very bytes on
the flash. Another session put its batch `memos-1` on the pen at 15:53, touching none of these files.
Evidence and four pictures: `docs/evidence/2026-12-16T1612-voices-paged-on-the-pen.txt`. Backups
`pen-hub-bak/voices-2` and `voices-3`; rollbacks `tools/pen_batch.sh rollback voices-3` then `voices-2`.

**The pen is silent as this is written, and it is the volume.** At 15:14:47 and 15:14:48 the factory's own
DevManager read two presses of 音量减 and stepped the volume from 60 to 30 to 0; nothing in this session
writes to an input device. Every start of the app sets `MasterP` to the saved 0. The sound path is whole:
with a quiet sine at 10, 30 and 60 percent the speaker device ran each time, and at 0 it never opens
(`eq_drc_process` in its low-power mode). The volume was left at 0 for the owner to set.

**Not verified.** A finger on the 音色 cell, on the tiles, on the two keys of the pager and along a drag
of the page, and an ear on the ten voices: which one the owner keeps. 温柔女声 is the one in use, the
owner's own state of the first round, put back after the checks.

## 我的音乐, steps 1 and 2, on the pen's flash (2026-12-17 11:37): the helper and the road in; the pen's pages are still to come

Batch `music-2` (seven files) applied at 11:37:43 from `poteto/music-library` (`25c36c0` plus the batch):
`sharehttpd` (24,872 bytes), `share-index.html`, `pen_cmd.sh`, `recorder_once.sh` replaced, and
`lib_once.sh`, `lib_play.sh`, `lib_stop.sh` new. The four replaced files were, before the write, the
same bytes on the pen, in the branch's base and on the trunk (read at 11:35: `dc50d519…`,
`4988eb50…`, `28479287…`, `494cddfe…`), so nothing of another session's was overwritten. Backups of
the four are in `/userdata/vibewand/pen-hub-bak/music-2/` and `pen-backups/music-2/`; rollback is
`tools/pen_batch.sh rollback music-2`. The stock app was not restarted (pid 900 before and after):
the hook runs `pen_cmd.sh` afresh for every request and the share server is started anew by every
传到手机. Before the batch the pen was looked at: the hotspot session had had `hostapd` up and a
`sharehttpd` on `10.201.126.1` until 11:31, and its stage `/tmp/pen-batch/hotspot-1` was gone by
11:33, with the pen back on `192.168.118.137`; no other adb client was on the Mac.

- 11:36, the pre-flight, in the pen's RAM with the pen's own tools (`pen_batch.sh check music-2`):
  the syntax of the five scripts under ash; `sharehttpd` an aarch64 ELF; the page carrying the
  music tab; the dispatcher's `lib-*` line; the helper filing two songs made by the pen's `sox` and
  `lame` (`{"ok":true,"id":"m20261217T113626",…}`), listing them (`"count":2`), playing one
  (`"phase":"playing","pos":56,"total":231`), silenced by `killall aplay` (`"phase":"stopped","pos":100`),
  going on from 100, nothing of the chain left after `lib-stop`, and a delete.
- 11:39, through the real hook (the flash's `pen_cmd.sh`): `POST /lib-list` →
  `{"ok":true,"count":0,"free":499245,"total_bytes":0,"mode":"list","tracks":[]}` (the evening before
  it said `unknown_verb`); `POST /lib-add` with `verify01` →
  `{"ok":true,"id":"m20261217T113914","title":"verify01","artist":"","dur":3}`, the file at
  `/userdata/vibewand/music/m20261217T113914.mp3`.
- 11:39, the real server from the flash, started as `rec-share-on` starts it (`MUSIC_DIR` set), bound
  to the pen's Wi-Fi address `192.168.118.137:18798`, asked from the pen: `api/ping` 200; the page
  with the music tab; `music/api/list` and `music/api/state` answered through the hook;
  `music/api/file/<id>` 200 with 49,136 bytes; **`POST music/api/upload` with a 3 s MP3 →
  `{"ok":true,"id":"m20261217T113917","title":"wg1ghcb6","artist":"","dur":3}` and the list at two**;
  the recorder's `api/list` as before (its own two recordings).
- 11:41, the two test songs deleted through the hook (`lib-delete`), the library empty, the hook's
  working directory without a `lib-*.in` or `player*` file of this feature's.

**Not done by a person:** the page from a phone over the air (this Mac was on another network than
the pen: `curl` on the pen stood for the phone), a song heard on the speaker (the volume), and the
pen's own pages (step 3: `LibraryPage.qml`, `TrackListPage.qml`, the home's card).

## 我的音乐's pages on the pen's flash (2026-12-17 22:07): the card, the player and 歌单

Batch `music-3` (eight files) applied at 22:07:27 from `poteto/music-library` (`551b4cf`, the trunk
merged in at `e3517d1`): `CastleHome.qml` and `PenKit.js` replaced, `LibraryPage.qml` and
`TrackListPage.qml` new, and four pictures under `/userdata/vibewand/assets/home/` (`sig-library`,
`glow-library`, `label-library` new; `sig-history` redrawn). The three replaced files were, before
the write, the same bytes on the pen and on the trunk (`c7aaee26…`, `79cbc7dd…`, `3be882cf…`,
read at 22:05), so nothing of another session's was overwritten. Backups of the three are in
`/userdata/vibewand/pen-hub-bak/music-3/` and `pen-backups/music-3/`; rollback is
`tools/pen_batch.sh rollback music-3`, then `tools/pen_restart.sh`.

**The card.** 说与听 is four wide cards again: 对话翻译, 语音速记, 识图朗读, 我的音乐, the music
last. This is the owner's “音乐播放放到第二页最后一个” (2026-12-16) on the home as it stood
after 听写 came and 朗读 left, and it meets “其他页面都是 4 个卡片” (2026-12-17). The earlier
reading of that word (the music third and 录音 moved to 记录与设置) no longer applied: 录音 is on
常用 and 记录与设置 holds four.

- 21:58, the pen's own Qt 5.9.4 drew the 说与听 page, the player and the list from RAM
  (`tools/ui_preview/render_pen.sh`, which now takes a page's name): the card with the lyre in
  amber, the player with its marks drawn (no glyph of the font), the list reading the real hook
  and saying 笔里还没有歌. The pictures are in `docs/evidence/` as `2026-12-17T2158-pen-*.png`.
- 22:06, the pre-flight in the pen's RAM (`pen_batch.sh check music-3`): every page of the stock
  stack, the two under it with a way back, the home naming the card and opening the player, the
  player opening the list and reading the state, `PenKit` with its `onerror`, four PNGs under the
  limit.
- 22:07, applied: eight sha256 read back as sent; the `.qmlc` caches cleared.
- 22:07, `tools/pen_restart.sh`: restarted through the wrapper in 8 s, the hook `{"ok":true}`, the
  home loaded from `CastleRoot.qml`, **0 QML problems**, the panel on (`bl_power=0`, `dpms On`,
  `vop=ACTIVE`).
- 22:09, through the live hook after the restart: `lib-add` files a song into the library on
  `/mnt/sdcard` (`{"ok":true,"id":"m20261217T220922",…}`), `lib-list` shows it,
  `GET /state/player-state` answers, `lib-delete` removes it. The app ran on (pid 4629, state S).

**Not done by a person:** a tap on the card (the pages inside the app are known by the hook's
answers and the pen's own draws from RAM, not by a frame of them in the app: there is no
screenshot on the pen), a song heard on the speaker (the volume), a upload from a phone.

**A finding, not this feature's:** `lame --tt "小星星"` on the pen writes a `TIT2` frame of three
bytes, the encoding byte and a BOM and no text, so a song made that way is filed under its file's
name. The helper reads that empty title and falls back, as it should. An MP3 from a phone carries
its own tag and is not touched by this.

## 传歌 fixed on the pen's flash (2026-12-18 11:32): the share verb's name, and a refusal said

The owner tapped 传歌 on 2026-12-18 before 11:04 and nothing happened. Read on the pen at
11:04: the hook's working directory held `lib-list.in`, `lib-mode.in` and `lib-step.in` from the
owner's taps (11:01 to 11:02) and no `lib-share-on.in`; the verb asked by hand of the
dispatcher, the helper and the recorder in turn answered `unknown_verb`, `unknown_verb`,
`{"ok":true,"share":{"on":true,…}}`. The helper did `exec "$RECORDER" "${verb#lib-}"`, which
passes `share-on`: the prefix must change to `rec-`. And the page, on the refusal, set a
property nothing showed. No test had called the verb (`RECORDER` was `/usr/bin/true` in the
fixture).

- 11:20, `tests/test_library.py::test_the_share_verbs_reach_the_recorder_as_its_own`, with a
  recorder that writes the verb it heard: `['share-on'] != ['rec-share-on']` before the fix,
  green after.
- 11:25, from RAM on the pen with the pen's recorder and server: `lib-share-on` →
  `{"ok":true,"url":"http://192.168.118.137/24138944/"}`, the page 200, the music tab's list
  through the hook, `lib-share-off` → no server. Two false `no_server` before that clean run:
  a server started by hand during the diagnosis held port 80, and the recorder's
  `pidof sharehttpd` needs a moment after a kill.
- 11:31, the pre-flight (`pen_batch.sh check music-4`), the same from the batch's own copy:
  the address back, the page 200, stopped.
- 11:32:17, batch `music-4` (two files) applied; `tools/pen_restart.sh`: 6 s, the hook
  `{"ok":true}`, 0 QML problems.
- 11:33:57, **through the live hook, as the page's tap reaches it**: `POST /lib-share-on` →
  `{"ok":true,"share":{"on":true,"url":"http://192.168.118.137/46071499/"}}`, one `sharehttpd`,
  the page 200, `music/api/list` through the hook; `POST /lib-share-off` →
  `{"ok":true,"share":{"on":false}}`, no server. The two files on the flash are the trunk's
  (`605fcaf2…`, `74f4891b…`, `c609d81`); backups in `pen-hub-bak/music-4/` and
  `pen-backups/music-4/`; rollback `tools/pen_batch.sh rollback music-4` then `pen_restart.sh`.

**Not done by a person:** the tap itself after the fix, and what the QR panel shows.

## What is on the pen now (2026-12-14 08:15)

4. **`launcher-2` (12:28:58), the V2 城堡夜景 home screen, over the USB cable alone.** The owner confirmed it at 12:2x
   (“设备插上了，继续吧”) with the pen away from home: it has no Wi-Fi there (`wlan0` has no IPv4 address) and
   reaches neither 192.168.50.203 nor the dev Mac. 9 files verified: `/userdata/vibewand/Main.qml` 44,737 B
   `dcf690bd…`, and under `/userdata/vibewand/assets/`: `castle-bg.png` 28,656 B, `thinking-bg.png` 5,080 B,
   `stars-1/2/3.png` 884 / 869 / 828 B, `owl-up.png` 1,114 B, `owl-dn.png` 991 B, `wifi.png` 426 B. The upstream
   HUD's 18 sprites in the same directory are untouched. The pre-flight (`check`) had run in the pen's RAM at 12:27
   with 0 error and warning lines. Backups: the pen keeps launcher-1's `Main.qml` in
   `/userdata/vibewand/pen-hub-bak/launcher-2/`, and the Mac pulled it over USB to `sogou-wand/pen-backups/launcher-2/`
   (29,422 B, sha256 equal to `pen-batches/launcher-1/Main.qml`). Rollback: `tools/pen_batch.sh rollback launcher-2`.
   The pen had been rebooted at 10:55 and was in stock mode; the write was done there and the pen switched to wand
   mode at 12:29. `Main.qmlc` was made again (269,564 B).

All three earlier owner-confirmed batches are applied and SHA-256 verified on the pen's flash, with backups both on
the pen (`/userdata/vibewand/pen-hub-bak/<batch>/`) and on the Mac (`sogou-wand/pen-backups/<batch>/`), and
one-command rollback (`tools/pen_batch.sh rollback <batch>`):

1. **`launcher-1` (07:38:02):** `/userdata/vibewand/Main.qml` (29,422 B, sha256 `0362bf33…`), `Main.qmlc` cleared.
   Off-screen renders with the pen's Qt 5.9.4 saved in `docs/evidence/2026-12-14T0756-launcher1-*.png` (all 8 pages)
   and live server-populated `words`/`history` in `docs/evidence/2026-12-14T0805-launcher1-{words,history}-live.png`.
2. **`services-1` (07:57:39):** 6 files verified (`/userdata/system/dicpen` & `/userdata/vibewand/dicpen` `acfa2ce9…`,
   `housekeeping.sh` `736a9301…`, `sync_lookups.sh` `6d05b883…`, `capture_helper.sh` `35cd7fbe…`, `config.json`
   `a89790c9…` pointing `host_ips` and `api_url` at `192.168.50.203`). Wrapper restarted via `sg_launch.sh` at 08:03:
   - `dicpen` pid 8357, `vibewandd` pid 8387 (`Discovered & connected over wifi (192.168.50.203:8766)`),
     `penmoused` pid 8389, `capture_helper.sh` pid 8390 (long-polling `http://192.168.50.203:8790/api/pen/capture/wait`),
     `qmlscene` pid 8431 (zero QML warnings/errors).
   - `sync_lookups.sh` ran at 07:58:12 and pushed 10 real rows (`1..10`) from `/userdata/databases/dictpen-DATA.db`
     (`{"added": 10, "known": 0, "skipped": 0}`, `lookup_sync.cursor = 10`).
3. **`revival-1` (07:57:43):** 4 files verified (`/etc/hosts` `cc2a0383…`, `/etc/ssl/certs/ca-certificates.crt`
   234,885 B `f3a13671…`, `582ee95a.0` & `a3f2b6ce.0` `3ae20fa1…`).

**Real-pen end-to-end revival probes (08:13–08:15, through `/etc/hosts` and trusted root CA, no `-k`):**
- `http://tr.teemo.cn/tr/wifi/test.do` -> HTTP 204
- `https://api.zhiyin.sogou.com/health` -> HTTP 200
- `POST http://tr.teemo.cn/api/little/timo/qa` (`为什么彩虹有七种颜色`) -> HTTP 200, 9 s, 139 chars, plain Chinese answer from Hermes.
- `POST https://api.zhiyin.sogou.com/apis/mt/v1/translate_text`:
  - `zh->en` (`今天天气真好，我们去公园玩吧。`): 4 s -> `"The weather is really nice today—let's go to the park and have some fun."`
  - `zh->ja` (`请问洗手间在哪里？`): 3 s -> `"すみません、トイレはどこですか？"`
  - `zh->fr` (`我想喝一杯水。`): 4 s -> `"Je voudrais boire un verre d'eau."`
  (Note: our first probe at 08:06 caught a live bug where sharing `X-Hermes-Session-Id` caused Hermes to reply in Chinese; `60906e5` made translations stateless and fixed it.)
- `POST https://api.zhiyin.sogou.com/apis/tts/v1/synthesize` (female):
  - `zh-cmn-Hans-CN`: HTTP 200, 14,112 B MP3 (`fff364`), 6 s
  - `en-US`: HTTP 200, 15,120 B MP3 (`fff364`), 1 s
  - `ja-JP`: HTTP 200, 10,368 B MP3 (`fff364`), 2 s
  - `fr-FR`: HTTP 200, 9,648 B MP3 (`fff364`), 1 s

## Measurements that no requirement asks for yet

**The pen's voices are women's.** 23:02 on 2026-12-13. Two WAVs the pen had synthesized itself were pulled
from its RAM: `/tmp/vw_tts.wav` (wand daemon) and `/tmp/tts_tmp.wav` (factory app):

```
uv run python scripts/wav_pitch.py docs/evidence/2026-12-13T2302-wand-mode-speech.wav docs/evidence/2026-12-13T2302-stock-speech.wav
2026-12-13T2302-wand-mode-speech.wav: 3.47 s, 99 voiced frames, median pitch 222 Hz (middle half 175 to 256 Hz)
2026-12-13T2302-stock-speech.wav: 0.94 s, 23 voiced frames, median pitch 225 Hz (middle half 164 to 232 Hz)
```

An adult woman's speaking voice sits around 165 to 255 Hz, a man's around 85 to 155 Hz. Listening once by ear
still awaits the owner.

**faster-whisper on the server.** 01:39. `deploy/203/probes/k_whisper.sh`, VERIFIED in 131.5 s
(`docs/evidence/2026-12-14T0139-203-whisper-french.txt`). A 2.34 s French sentence spoken by the server's
own voice Thomas: `base` loaded in 33.7 s (download included), first decode 1.9 s, warm 1.3 s. Server has
`say` voices for all four languages of R3 and R4: Tingting (zh), Samantha (en), Kyoko (ja), Thomas (fr).

**There is no framebuffer screenshot on this pen.** 23:19–23:21 on 2026-12-13. `/dev/fb0` reads as zeros
because Weston composites on the GPU. `tools/pen_render.sh` renders our QML off-screen with the pen's Qt 5.9.4
(`QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QMLSCENE_DEVICE=softwarecontext`, `grabToImage.saveToFile`,
vertically un-flipped with `sips -f vertical`). Factory app screens can only be captured with a phone camera.

**The camera works in wand mode and needs its lamp.** 23:23–23:24 on 2026-12-13. `tools/pen_capture.sh`
took three frames at 1.93 s intervals over Wi-Fi. With the lamp off mean luma is 0.9; `2026-12-13T2114-camera-frame.png`
shows a bright ~35 px band across the middle. N8 (how much printed text fits in that strip) awaits real paper.

**macOS Vision text recognition.** 23:15 on 2026-12-13 on macOS 15.7.7 dev Mac: `docs/evidence/2026-12-13T2315-ocr-sample.png`
returned "小猫在花园里追蝴蝶。The quick" and "brown fox" in 586 ms. Verified on the real home server 192.168.50.203
(macOS 13.6.9 Intel) at 08:23 on 2026-12-14 (`docs/evidence/2026-12-14T0823-203-vision-ocr.txt`, VERIFIED 46.6 s):
`VisionReader.read()` decoded the 460,800-byte NV12 fixture (`tests/fixtures/camera/one_line_zh_en.nv12.zlib`,
all four 90-degree rotations) in **2,162 ms**, returning `'小猫在花园里追蝴蝶。 The quick brown tox'`.

**The USB cable carries a batch when the pen has no network.** 12:26 on 2026-12-14, with RAM copies only and
sha256 checked on each: `adb push` took 426 B, 5,080 B, 28,656 B and 44,737 B from the Mac to the pen, and
`adb pull` brought 426 B and 28,656 B back, with adbd alive after each. The sustained read that wedges adbd
starts at about 50 KB, so `tools/pen_batch.sh` refuses a file over `MAX_USB_BYTES` (49,152) and takes USB
(`TRANSPORT=auto`) whenever the pen cannot reach this Mac's two servers. Two things it met on the way: adb
refuses a shell command over 4 KB (`error: shell command too long`, sent by the client before anything reaches
the pen), so the install and rollback scripts now travel as files; and in `adb shell` without a terminal busybox
`ps` does not list commands, so the tools read `ps -ef`.

**A fixed session header and a carried history work together on the home Hermes.** 23:59–00:01, twelve runs:
`docs/research/hermes-and-home-assistant.md`.

## The server, deployed from itself (2026-12-15 22:46 to 2026-12-16 12:30): production still on `60906e5796b9`, the switch waits for the environment file

The home-side session works on 192.168.50.203 itself, out of a clone of `main` in `~/src/pen-hub`:
`deploy/203/apply-local.sh` (fetch, stage, apply, backup, verify, rollback, status) where `scripts/deploy_203.sh`
went through Hermes, and `deploy/203/checks.py --rehearse` for everything that has to be asked before a switch.
Every time below is 203's own clock (CST).

**Production, not touched by this work.** Release `60906e5796b9`; hub pid 49743 and gateway pid 49753 since 12-14
08:34:36; `~/pen-hub/shared/env` of 12-14 08:12, seven settings and no fallback brain in it; root CA fingerprint
as on 12-14 01:41; the pen away from home (`pen_connected: false`). `deploy/203/status.sh` at 22:46:49 on 12-15
(`2026-12-15T2246-203-status-before-deploy.txt`) and `apply-local.sh verify` at 12:30:39 on 12-16
(`2026-12-16T1230-203-apply-local-verify.txt`): hub `/healthz` 200 `{"hermes": "ok"}`, gateway probe 204, the
TLS door 200 against the root CA, both agents running with their files mapped from `releases/60906e5796b9`.

**Vision on macOS 13: fox came out tox, and the fix measured.** The hub keeps, of a frame's four readings, the
one whose confidence times its length is larger. 07:39 on 12-16, `deploy/203/probes/l_vision_turns.py` on
`34eef7970f5f` (`2026-12-16T0739-203-vision-turns.txt`): Vision revision 3 reads turns 0 and 270 of the fixture as
`小猫在花园里追蝴蝶。 The quick brown tox` (30.0) and turns 90 and 180 as `…The quick brown fox` (29.0): the wrong
ones win by the one space. 10:45, `m_vision_variants.py`, eleven settings over the four turns
(`2026-12-16T1045-203-vision-variants.txt`): with revision 2 the upright readings score 29 and the two upside-down
ones 13 and 14. `7a5ff5a` uses revision 2 on macOS 13. After it, 11:51 on 203: `tests/test_vision.py` and
`test_capture.py::test_the_systems_own_recognition_reads_the_camera_frame`, 6 passed; and
`deploy/203/probes/n_read_photo_route.py` (`2026-12-16T1151-203-read-photo-route.txt`), `POST /api/pen/read-photo`
on an instance of `33c8c8028220` for the moment, bound to 127.0.0.1: the whole line,
`小猫在花园里追蝴蝶。The quick brown fox`, five times out of five, in 0.93, 0.58, 0.55, 0.53 and 0.55 s.

**The suite on 203, with the environment README's "Run the checks" now gives.** 10:46 to 10:56 on `fd39af8355e9`,
before the Vision fix: 4 failed, 1085 passed, 33 skipped (`2026-12-16T1046-203-pytest-after-the-pull.txt`; the four
were the tox readings). 11:51 to 12:01 on `33c8c80`: 1089 passed, 33 skipped
(`2026-12-16T1151-203-pytest-on-33c8c80.txt`). 12:20 to 12:30 on `670954b`: **1089 passed, 33 skipped, 0 failed**
in 598 s, ruff and its formatter clean (`2026-12-16T1220-203-pytest-on-670954b.txt`). The 33 are one thing: 28 want
the tree-sitter QML parser, four the pen's build toolchain (rust-lld) and one the upstream checkout; none of them
is on 203.

**A rehearsal of `33c8c8028220`, 12:13:37 to 12:15:17** (`deploy/203/checks.py --rehearse`,
`2026-12-16T1213-203-rehearsal-33c8c80-current-env.txt`): the release's hub, its gateway and the owner's pages on
instances for the moment, bound to 127.0.0.1 alone on 8795, 8768, 8769, 18080, 18443, 18780 and 18783, with
copies of the records and of the certificate set, the model read where it lies, a Hermes conversation of their
own. 76 ok, 1 failed: the fallback brain is not in today's environment file. What was asked: read-photo whole in
0.93 s; the three fixtures heard in 0.08 to 0.10 s; AI chat in 5.28 s and by voice in 4.54 s (117 and 130
characters); four translations through the hub in 3.14 to 4.65 s; voice translation in 4.30 s; one memo, and the
same memo again under the same key; lookups `added: 0, known: 10`; the gateway's 问百科 in 4.08 s, 116
characters; 对话翻译 over TLS in 2.64 to 8.76 s; speech in four languages in 1.19 to 4.75 s; the leaf the gateway
serves is the one on disk; the five pages and six exports behind a passphrase made for the moment. The hub and
the gateway as they serve were asked nothing: production's gateway log has no line of that time.

**A defect of the home side, and what it reached.** The first run of the rewritten `checks.py --rehearse`, 12:07
to 12:09, ran its checks a second time against the hub and the gateway as they serve, with writes on. On the
gateway: one 问百科, `为什么彩虹有七种颜色`, at 12:09:15, in the pen's Hermes conversation `pen-hub:main`, where it
stays. The answer began "哇，你又问啦": the conversation remembers the checks of 12-14, as answer 4 of
`docs/handoffs/203-answers-2026-12-16.md` says. Four translations (stateless) and four synthesized clips, nothing
kept. On the hub, `60906e5796b9` has `capture`, `capture/wait` and `lookups` alone: the new routes were 404 and
`/api/pen/lookups` answered `added: 0`; `lookups.jsonl` and `memos.jsonl` are as they were on 12-14
(`2026-12-16T1209-203-production-gateway-log.txt`). Fixed in `1214c10`: `--rehearse` asks nothing of the services
as they serve, and without `--write` a run against them files nothing and asks nothing.

**The gateway's 对话翻译: one answer in sixteen was a reply.** In the rehearsal the zh→en sentence came back in
Chinese, a reply to the child and not a translation, in 8.76 s; the same sentence through the hub's
`/api/pen/translate` was translated in 3.70 s. Twelve more (`2026-12-16T1216-203-gateway-translate-samples.txt`):
all translated, in 2.55 to 5.00 s. The gateway's interpreter has been stateless since `60906e5`; the reply came
all the same, once in sixteen. For the dev side to look at.

**The switch: not done.** Three things had to hold first. (1) The complete environment file on 203: it has not
come. It is on the NAS, in the owner's home folder (`homes/liang.zhao/Drive/secrets/pen-hub-203.env`: 706 bytes,
the ten settings, none empty, put there 11:17 on 12-16; read by name alone). 203's Synology Drive session syncs
the shared folders and not the home folder, and that client has logged nothing since 12-13 20:38. Which way it
comes is the owner's to say. (2) A rehearsal with that file: waits for (1). (3) The scripts on `main`: `a4cf22c`,
`1214c10`, `670954b` and this commit. Until then production keeps its release and its environment file. The way it
goes, each step kept as evidence: `apply-local.sh fetch`; `stage <the pushed head>`;
`checks.py --rehearse --env <the staged file> --release <that release>`; `apply-local.sh apply <the staged file>
<head>`; then `status.sh`, `checks.py` (a smoke test), `restart_test.sh`, and `apply-local.sh rollback 60906e5796b9`
if any of it fails. `stage`, `backup`, `verify` and the refusals ran on 203 (`2026-12-16T1230-203-apply-local-verify.txt`);
`apply` and `rollback` have not.

**Where each requirement stands (2026-12-16 12:30).** What is new is the server's half, on an instance of
`33c8c8028220` on 203. Nothing is new on the pen, which is away from home.

| # | Requirement | State | What holds now / what is still needed by hand |
| --- | --- | --- | --- |
| R1 | Scan and look up | NOT VERIFIED (as on 12-15) | `/api/pen/lookups` on the instance: the ten rows the pen posted are known, `added: 0`; `/api/history` lists 10 and `/api/words` 3, and the CSV exports are 868 and 246 bytes, as on production on 12-14. Needs hands on the pen: scan 5 English words (meaning + pronunciation) and 1 Chinese sentence, on video. |
| R2 | The function list is the home screen | PARTIAL (as on 12-15) | Nothing of it is on the server. Needs hands on the pen: a tap on all 9 items and the back gestures (N7). |
| R3 | 问百科 and AI 聊天 | PARTIAL (pen->203->Hermes wire verified 12-14; the routes measured on 203) | `/api/pen/ask` 5.28 s, 117 characters; `/api/pen/voice-ask` 4.54 s; the gateway's 问百科 4.08 s, 116 characters (cap 200). Needs hands on the pen: 10 问百科 + 10 AI 聊天 spoken questions, on video, and N2. |
| R4 | Conversation translation | PARTIAL (as on 12-15, measured again) | Four pairs through the hub (3.14 to 4.65 s) and over the gateway's TLS (2.64 to 8.76 s); speech in zh, en, ja and fr. One gateway answer in sixteen was a reply, above. Needs hands on the pen: 5 zh, 5 en, 1 ja, 1 fr spoken translations. |
| R5 | Word book, history and the backend | PARTIAL (as on 12-15) | On the instance, behind a passphrase made for the moment: the five pages and six exports, all 200. Through the token's door: `/api/words`, `/api/history`, `/api/memos`, `/api/readaloud`, the search `?q=ove` (1 and 3 rows) and the six exports. The owner's own passphrase was not used. Needs hands on the pen: scan 10 fresh words and find them in the backend. |
| R6 | Voice memos and the backend | NOT VERIFIED (backend ready) | `/api/pen/voice-memo` on the instance: 0.08 s, one memo, and no second one under the same key; `/api/memos` lists 2 rows, the new one and the one that was there. Needs hands on the pen at home: speak 3 memos and find them in the backend. |
| R7 | Pushed read-aloud | NOT VERIFIED (backend ready) | `/readaloud` on the instance: 200. Needs hands on the pen: push a 200-character text and hear every character, on video. |
| R8 | Online on the home server | PARTIAL | Production is `60906e5796b9` with the restart test of 12-14. The new release is staged and rehearsed, not switched; its restart test has not run. |
| R9 | The brain is down | NOT VERIFIED | Production's environment file has no fallback brain, and the rehearsal says so. Stopping Hermes is the owner's word. Needs: with the owner present, stop Hermes, ask once on the pen, and hear the fallback answer or the failure sentence; then Hermes back. |
| R10 | Read a line through the camera | PARTIAL (the server's half reads the fixture whole since `7a5ff5a`) | Before the fix the ruling was PARTIAL for tox; now `POST /api/pen/read-photo` on an instance of `33c8c80` on 203 reads the whole line, 5 of 5, 0.53 to 0.93 s. On the fixture alone: the two archived frames of the real pen read no text on the dev Mac, and there is no new fixture. Needs hands on the pen at home: printed Chinese and English, the time from tap to speech, how much of a line one frame holds (N8). |

**笔回家后要做的**, after the switch, each on video where the 12-15 table says so:

- R1: scan 5 English words and 1 Chinese sentence.
- R2: tap all 9 items and the back gestures (N7).
- R3: 10 问百科 and 10 AI 聊天, spoken.
- R4: 5 zh, 5 en, 1 ja, 1 fr spoken translations.
- R5: scan 10 fresh words; find them and export.
- R6: speak 3 memos at home; find them in the backend.
- R7: push a 200-character text; hear all of it.
- R10: printed Chinese and English under the pen; tap to speech, timed; N8.
- R9, only with the owner present: Hermes stopped for one question.
- A spot-check of R1 to R7 on the new release.

**Known gaps.**

- A memo cannot be deleted from the backend (answer 10: a product gap, to be added).
- 问百科 and AI 聊天 share `pen-hub:main` and never start over (answer 4: the owner's word before it changes).
- The gateway's 对话翻译 answered a reply once in sixteen, stateless as it is.
- No frame of printed text from the real pen is in the repository.

## 听写's card on the home, the home laid out again (2026-12-17 11:05 to 11:40): drawn by the pen's own Qt from RAM; nothing on flash

**The owner's words.** About 11:00, to the question of 听写's entry (A, a row in the factory's 生词本 page, or
B, a card on the home): “B”. Three layouts of a fifth page were drawn for a pick (`docs/design/home-dictation/`,
by Qt 6 on the Mac). 11:23, instead of a pick: “我觉得可以是首页 3 个，查词典、AI 聊天、录音。其他页面都是
4 个卡片，归归类排就可以了”.

**What stands** (branch `poteto/dictation`): the home keeps four pages. 常用 holds three tall cards, 查词典,
AI 聊天 and 录音 (96×124 at x 10, 112, 214); each other page four wide cards (148×58): 说与听 (对话翻译,
语音速记, 识图朗读, 朗读), 记录与设置 (生词本, 听写, 历史记录, 设置) and 音乐 (the four plays, as they were).
听写's card is at x 160, y 24 of 记录与设置, beside 生词本; a tap opens `DictationPage.qml`. **The grouping of
the twelve is mine**, for the owner left it to me; the four pages are pinned in `tests/test_unified.py`
(`test_the_home_opens_with_the_three_the_owner_named_and_groups_the_rest`), with the fifteen hit boxes, and
the taps and drags of all four pages under Node. `scripts/build_home_art.py`: `--check` said “up to date”
before the change (the committed pictures redraw byte for byte on the Mac); after it there are 62 pictures:
three new for 听写 (a pencil over three ruled lines, the light `#8fe6ff`, the name in sixteen pixels), and the
seven cards that changed between tall and wide redrawn in their new sizes, `title-0` as 常用. Batch `home-1`
refilled by its `make.sh`: 66 files; its `check.sh` now refuses a pen without the four files of 听写's pages.

**Drawn by the pen's own Qt from RAM** (`tools/ui_preview/render_pen.sh`, 11:33 to 11:34, no QML error, 73
files pushed to `/tmp/ui-preview` and nothing under `/userdata` touched):
`docs/evidence/2026-12-17T1133-pen-home-p1.png` to `-p4.png`, and `2026-12-17T1134-pen-home-p3-pressed.png`
(a finger on 听写: its plate lights and a breath of gold rounds the medallion). `docs/images/home-pages.png`,
the README's picture, is these four.

**Not verified.** The owner's eye on the grouping. A tap by a finger on any page, 听写's card first of all.
The home on the pen's flash: still the four pages of 2026-12-15; batch `home-1` is not applied. One reading
of the render tool: it pushed the same 73 files at each of the five renders, so its “already staged” check
did not spare them.

## 听写's batch, checked in the pen's RAM (2026-12-17 11:52 to 12:05): `dictation-1` passes, `home-1` waits for it; nothing on flash

**The whole suite: 1423 passed, 1 skipped** (`uv run --offline pytest -q`, 10 min 25 s), the batch test among them.

**Batch `pen-batches/dictation-1/`**, seven files by its `make.sh`: `dict_once.sh`, `DictationPage.qml`,
`DictationRunPage.qml`, `DictButton.qml`, `Dictation.js`, and two files shared with other sessions,
`pen_cmd.sh` (the trunk's with the `dict-*` line) and `housekeeping.sh` (the trunk's with the line that
starts `dict-sync` once a minute, RD6). `unified-1`, `music-1` and `recorder-1` are refilled by their
makers; `music-1` and `recorder-1` leave 听写's five files to this batch, and `recorder-1` keeps the
dispatcher of before 听写.

**The tool carries a big file over USB now.** `dict_once.sh` is 60,410 bytes, over the 49,152 that one
adb push carries (everything shipped before was under 44.9 KB), and the pen was on Wi-Fi `test1`
(192.168.118.137) while this Mac was on another network, so Wi-Fi was no road. `tools/pen_batch.sh` takes
a file over the limit in pieces of 40 KB, in the order `split` names them, joins them on the pen, and
checks the sha256 of the whole as every file's. A backup pulled from the pen must still be under the limit.

**Pre-flight in the pen's RAM, 11:59:** `TRANSPORT=usb tools/pen_batch.sh check dictation-1` passed
(`docs/evidence/2026-12-17T1159-dictation-1-check-in-ram.txt`): the three shell files parse under the pen's
ash, and the helper answers `dict-sources` with its directory in RAM: `{"ok":true,"mode":"en","gap":10,
"sync":"never","running":false,"words":{"today":0,…},"wrong":0,"books":[],"frame":null}`. **12:00:**
`check home-1` brought its 66 files into the RAM with their hashes, and its `check.sh` stopped at
`DictationPage.qml` missing on flash, as it should: a home with a 听写 card must not go to a pen without
the pages the card opens. So the order at the apply is `dictation-1`, then `home-1`.

**Read on the pen, never written:** `pen_cmd.sh` on flash is `16596c94…`, not the trunk's `28479287…`:
another session's lines are in it (`lib-*` handed to `lib_once.sh`, and `lib_stop.sh` before a
`voice-start`, `tr-start` or `rec-start`: the music library's work, on the pen and not in the trunk).
`housekeeping.sh` on flash is the trunk's (`736a9301…`). **At the apply the dispatcher that goes on is
the pen's copy plus the `dict-*` line**, read again right before the write; the trunk's alone would take
the other session's lines off the pen.

**Not verified.** The apply itself. The pages inside the app on the pen: sound, the screen kept lit, a
finger on the card and on every page. The sync against the hub at home (203 still runs the old release).

## The trunk's 朗读 removal merged into 听写 (2026-12-17, 18:55 to 19:25): the home without 朗读, `dictation-1` carries the home; nothing on flash yet

**What met.** While the home was being laid out (11:23 to 12:10), another session dropped 朗读 on the
owner's word and put `drop-readaloud-1` on the pen (11:53); the trunk went to `08f6db1`. The owner, at
about 18:50: “可以，合主干，合完了推笔”.

**The merge** (`poteto/next` into `poteto/dictation`; twelve files conflicted). `CastleHome.qml`: 常用
keeps its three tall cards; 说与听, which was to hold four wide cards with 朗读, holds three tall cards
(对话翻译, 语音速记, 识图朗读), like the first page; 记录与设置 and 音乐 as laid out. `build_home_art.py`:
six tall cards, eight wide, no picture of 朗读. The hub keeps 听写's stores, routes and pages and has
none of 推送朗读's. The tests state fourteen cards, `[3, 3, 4, 4]` and the taps of every page. The art is
redrawn (59 pictures, `--check` “up to date”) and the batches refilled in order: `home-1` 63 files,
`unified-1` 70 lines, `music-1` 37, `recorder-1` 27, and **`dictation-1` now 21**: the helper, the pages,
the dispatcher and housekeeping, the home with its card and the fourteen pictures that differ from the
trunk before it (the three of 听写, the nine of the three cards that became wide, the first page's name),
so that one apply puts the card and the pages it opens on the pen together and one rollback takes both off.

**The suite on the merged tree:** first run 1368 passed and 2 failed (my nav test still named the page
`/readaloud`: fixed; a tuner timing test), second run **1371 passed and 1 failed**: the radio scope's
frame timing, which passes and fails by turns alone on the untouched trunk too.

**Drawn by the pen's own Qt from RAM, 19:00:** `docs/evidence/2026-12-17T1900-pen-home-p1.png` to
`-p4.png` and `-p3-pressed.png`; `docs/images/home-pages.png`, the README's, is made of them. The
README has a row and a section for 生词听写.

**Read on the pen at 19:01, never written.** Its home is `drop-readaloud-1`'s (`bf6d4529…`), its
dispatcher music-2's (`16596c94…`: the music library's `lib-*` lines and the dead `readaloud-*` ones), its
housekeeping the old trunk's (`736a9301…`). Of the home's pictures the pen has 56 of the trunk's 59: the
three of 听写 are missing, and nine differ (生词本, 历史记录 and 设置 tall where the trunk has them wide,
and the first page's name). **The dispatcher that goes on the pen is built for it: the trunk's merged
dispatcher with the music library's lines and without the dead 朗读 ones (`68810245…`)**: the trunk's
alone would take the music feature's verbs off the pen.

## 听写 and the home laid out again, ON THE PEN'S FLASH (2026-12-17 19:25): batch `dictation-1`, the app restarted through its wrapper

**The owner's word, about 18:50: “可以，合主干，合完了推笔”.** The trunk took the branch
(fast-forward to `e5fd343`, pushed to `kylinzhao/pen-hub` after the secret scan), then the batch.

**Looked at the pen first (19:24).** No other adb client; the newest backup `drop-readaloud-1` (11:53),
nobody had written since; staged in RAM by other sessions: `drop-readaloud-1`, `hotspot-1`. The wrapper
(pid 882) in state `S`, the app its child.

**The dispatcher that went on is the one built for the pen, `68810245…`:** the trunk's merged
dispatcher, with the music library's lines (its batch `music-2` is on the pen, its branch not in the
trunk) and without the dead `readaloud-*` ones. The trunk's own copy would have taken the music
feature's verbs off the pen. In the batch directory it stood for the write only; the committed copy is
the trunk's.

**`tools/pen_batch.sh check dictation-1 && apply dictation-1` over USB, 19:25:50: 21 files verified on
the pen** (`docs/evidence/2026-12-17T1925-dictation-1-apply.txt`): the helper, its two pages, their
button, the hand-over file, the dispatcher, housekeeping with its tick, the home and the fourteen
pictures. The pre-flight's first two runs stopped on its own lists (it asked for pictures that are on
flash, not in the batch) and wrote nothing. Backups: 13 files under `/userdata/vibewand/pen-hub-bak/
dictation-1` and in `pen-backups/dictation-1` on the Mac. **Rollback: `tools/pen_batch.sh rollback
dictation-1`** (the home of `drop-readaloud-1`, the dispatcher of `music-2`, the old housekeeping and the
ten pictures back; the helper, the pages and the three pictures of 听写 away).

**Restarted through the wrapper, 19:26** (`tools/pen_restart.sh`: 8 s, “qml problems: 0”, panel
`bl_power=0 dpms=On enabled vop ACTIVE`).

**Through the pen's own hook, curl on the pen** (`docs/evidence/2026-12-17T1928-dictation-on-the-pen.txt`):
`dict-sources`, `dict-state` and `dict-sync` answer; `dict-prefs` keeps what it is given;
`dict-open` of the 生词本 answers `no_words`, for the pen's own lookups are seven failed scans
(`ove`, `wenocont天`, `J4`, `Tbarley`, `xiaomi`, `GHe`, `2`) and not one word; an unknown verb answers
`unknown_verb`; the music library's `lib-list` still answers. **The tick works:** housekeeping started the
sync at 19:26:40 and again at 19:27:38, and each said `away` (the pen is on Wi-Fi `test1`, the hub at home
out of reach). The stock log since the restart has nothing of ours.

**Not verified, and it needs a person at the pen.** A finger on the 听写 card and on the pages; the
pages drawn in the app; a word heard (English through `ttsManager`, Chinese through the plan or the pen's
own voice); the screen kept lit through a round; the home's four pages under a finger. **No round can
open on the pen until a real English word is scanned** (or a word book comes from the hub: 203 still runs
the old release, without the 词书 pages). The volumes: read `Volume=` in `dictpen-Cf.ini` and
`amixer sget MasterP` before blaming a sound path.

## 录音 and 我的音乐 on the pen's big partition, ON THE PEN'S FLASH (2026-12-17 21:55): batch `storage-1`

The owner asked at 20:03 why the recorder's page says 剩余 485.7 MB when “不是还有 2GB 吗”, and said
at 20:47 “肯定要挪啊，音乐和录音都应该用那 2GB”. `/userdata` is a 504 MB partition; `/mnt/sdcard`
is 2.87 GiB and held nothing of ours (`docs/research/recorder.md` section 2 has the partitions, what
was read about the stock app's use of it, and the owner's word). The work went through a worktree of
its own (`.worktrees/pen-hub-storage`, branch `poteto/storage`), and in the order the owner named at
21:24 (“跑完合主干啊，合完再上”): the suite, the trunk, the pen.

Before, read on the pen at 21:22:51: `rec-state` `free 507424768`; three recordings, sha256
`73a0545d…`, `d39163b3…`, `63a63507…`, and `index.tsv` `152c8507…`; the library's folder empty
(`library.tsv` 0 bytes, `prefs.json` 25 bytes).

`check storage-1` in RAM at 21:54:51, from the trunk `af74aa3`: the four helpers on the flash are the
ones the batch was cut from (`a6f15416`, `45fd7595`, `aff43f13`, `cadbaced`, hashes that make.sh
writes into check.sh from git); `/mnt/sdcard` mounted read-write, 3,007,557 KB free against 22,071
needed; no recording, no song, the share server off; `to_store.sh` moved a sample tree in RAM twice
with the pen's own BusyBox and left the old folders where they were when a copy differed.

`apply storage-1` at 21:55:53: five files verified (`recorder_once.sh` `15cf67b6`, `memo_once.sh`
`e7484493`, `lib_once.sh` `11c0918f`, `lib_play.sh` `24cba0df`, `to_store.sh` `4a23d4e7`), and
post.sh moved the folders: `STORE-MOVED: recordings -> /mnt/sdcard/vibewand/recordings (5 files)` and
`music -> /mnt/sdcard/vibewand/music (3 files)`. The old names are links to the new ones. Nothing was
restarted: the hook runs `pen_cmd.sh` afresh for every request.

Through the pen's hook (`POST 127.0.0.1:18791/<verb>`) at 21:57: `rec-state` `free 3078108160` (was
`507078656`), `count 3`; `rec-list` the three recordings; `lib-list` `free 3005965` (KB); `lib-state`
idle; `rec-memo-state` ok. Then a recording of three seconds through the hook: `rec-start`
`20261217T215746`, `rec-state` while it ran (`rec true`, `sec 3`), `rec-stop` `dur 4`, `bytes 16416`,
the file under `/mnt/sdcard/vibewand/recordings/` with its line in `index.tsv`, `rec-list` `count 4`;
`rec-delete` with the bare id, `count 3`, the file gone. The sha256 of the three recordings and of
`index.tsv` are as before.

The first move left `/mnt/sdcard/vibewand` and its two folders 777: a batch is installed under adb's
umask, 000. `5c74017` makes `to_store.sh` create them 755 before anything is copied. The suite: on
`b84cd55` 1425 passed and `music-1` failed (its copies of `lib_once.sh` and `lib_play.sh` were stale;
refilled in `af74aa3`); on `af74aa3` 1425 passed and the radio timing test
`test_radio_state_goes_buffering_then_playing_and_the_sound_flows` failed once under load, passing
three times alone; on `5c74017` **1427 passed in 720 s**; `ruff check` and `ruff format --check`
clean. The trunk `poteto/next` was fast-forwarded to `af74aa3` at 21:54 and to `5c74017` at 22:11;
with them the music library's commits up to `6749c0f` are in the trunk. The first `to_store.sh` was
taken off the pen by hand at 22:12:15, so that a second apply would not keep it as a pre-batch
original; `apply storage-1` again at 22:13:17: `to_store.sh` `6ef67ffc`, both names “already a
link”, the three folders `drwxr-xr-x`. Backups: `/userdata/vibewand/pen-hub-bak/storage-1/` holds
the four helpers of before, with the old default; `tools/pen_batch.sh rollback storage-1` puts them
back and removes `to_store.sh`, and nothing moves: the old helpers find the files through the links.
Between the two applies the music session's batch `music-3` went on (the home's card and the two
pages); it touched none of the five files.

What the page says is worked out from `rec-state`'s answer by its own arithmetic: “剩余 2935.5 MB”
and “约还能录 12524 分钟”. **Not done:** a finger on the page and a look at the screen (there is no
screenshot of the pen's framebuffer); a song uploaded after the move; what a computer sees of
`/mnt/sdcard` over MTP (`mtp-server` runs on the pen and its binary names `Sogou-sdcard`).

The record: `docs/evidence/2026-12-17T2155-storage-1-on-the-pen.txt` (check, apply, the hook's
answers, the second apply).

## The games, the first evening (2026-12-17 21:00 to 22:40): the keys measured from RAM, two pages of the home drawn by the pen; nothing on flash, no hand yet

The owner asked for games from the FoloToy AI Passport library (`docs/research/plays/games.md` §0), chose 节奏闯关 and 节奏大师, asked for more songs, and then set the rule that a game is played with the pen's keys and ears, not its small screen. At 22:08: “你先开发，具体的测试数据明天我上班了跟你一起测试”.

**On the real pen, over the USB cable, from RAM only, at volume 0 (the volume was `MasterP` 0 % and `Volume=0` in `dictpen-Cf.ini` before and after).**

| What | State | Evidence |
| --- | --- | --- |
| The pen's key devices | READ | `/dev/input/event2` `adc-keys`: `KEY_VOLUMEDOWN` (114), `KEY_VOLUMEUP` (115), `KEY_ESC` (1), `KEY_NEXT` (407), `KEY_PREVIOUS` (412); in the device tree the last two are labelled `trans:ch->for` and `trans:for->ch`; `event3` `gpio-keys`: `KEY_CAMERA` (212), the tip. Whether the body has more than the two volume keys: **not known, a finger is needed** |
| The side keys are an ADC the kernel polls every 100 ms | MEASURED | `poll-interval` is 100 in the device tree; a press written into event2 by `tools/keyprobe` (through the probe's own handle, which is the only one the kernel serves while the probe holds the grab) was handed to the reader only at the next tick of a 100 ms grid: fifteen presses in as many runs, each stamped at one phase of the second (`.300`, then `.055`, then `.970`), 5 to 87 ms after the write |
| A reader that polls sees an event soon after its stamp | MEASURED | the same runs: read 0.12 to 4.2 ms after the event's time, 8 of 10 under 2 ms |
| The keys' channel can be read directly | MEASURED | `/sys/bus/iio/devices/iio:device0/in_voltage2_raw`: 52 µs a read (36 to 56; one in some thousands at 3 to 5 ms), 1015 to 1023 at rest, scale 1.7578125 mV a count; a loop that reads and sleeps 500 µs turns 1412 times a second (1434 in a second run) |
| The event's own time | MEASURED | the wall clock: 1797515971.63 s, while the monotonic clock read 87003 s; the pen's wall clock was stepped by about a minute between 21:01 and 21:55 |
| `EVIOCGRAB` beside the factory app | MEASURED | granted (ioctl 0) four times while `/oem/bin/dicpen` ran with the hook; with it held the app's log grew only by its `wifiportal` lines every two seconds: no `Key Press`, no `setvolumn` |
| A press written by another process while the grab holds | MEASURED | dropped: neither the grabbing reader nor the factory app saw it (three runs with `evtest --grab`, one with `keyprobe g`). The kernel's `input_inject_event` serves the handle that holds the grab or nobody |
| `evtest` on the pen as a logger | FOUND | it buffers what it prints and loses it when it is ended, by SIGTERM or SIGINT: two runs with no event in the file. `tools/keyprobe` writes each line with a system call instead |
| The home's pages 5 and 6 | RENDERED OFF SCREEN BY THE PEN'S QT, NOT TOUCHED | `tools/ui_preview/render_pen.sh 4` and `5` from RAM: `docs/evidence/2026-12-17T2210-home-games.png` (游戏: 节奏闯关, 节奏大师, 跳舞的线, 听算口算) and `docs/evidence/2026-12-17T2212-home-recite.png` (背一背: 单词卡, 古诗接句, 成语接龙), six diamonds in the pager; the pages they open are being built |

**What this changes.** A rhythm game cannot take the keys from the input layer: a real press would reach it between 0 and 100 ms late. `pengame` reads the channel itself, every 500 µs, and holds event2 with the grab so that the factory app steps no volume (`games.md` §4). The channel's value while each key is held, a press's bounce, and how late the input layer reports a real finger are for the next day: `tools/pen_key_watch.sh 90 /tmp/keywatch.log` while the owner presses every key, then `scripts/analyze_keywatch.py /tmp/keywatch.log`.

**Not measured that evening:** how far a page's estimate of a beat is from the heard click (the pen sat at volume 0); the tip as a key on one of our pages; a clap on the microphone; anything by a hand.

## A song with no tag keeps its file's name (2026-12-18 11:50 to 12:50): found by the owner's eye, fixed in the page, the server and the helper; ON THE PEN'S FLASH, batch `music-5`

The owner uploaded a song from a phone at 11:50 and saw it as `cb0ym81i` in the list. Read on the pen:
`library.tsv` held `m20261218T115048 … cb0ym81i … 240 … 9632958`, and the hook's own `lib-add.in` still
held the eight marks `cb0ym81i` alone. The file's ID3 block is 35 bytes with one frame, `TSSE`
(`Lavf55.19.100`: the song was converted with ffmpeg), no `TIT2`, no `TPE1`, no ID3v1 at its end: the name
of the song is not in the file. So the helper did what it was written to do, "a song with no tag is
named after its file", and the file's name was the server's random part. The owner's pick: the name of
the file **on the phone**.

- The page sends the name as `X-Filename`, percent-encoded (`encodeURIComponent`); the server decodes
  it (`url_decode`: `%XX` both cases, `+` a space) and hands the hook `lib-add` with the part's name, a
  tab, the file's name; the helper takes that as the title of a song with no tag, the extension off,
  tabs and newlines changed to spaces, 200 characters at most. A tag in the file still wins. A song
  that reaches `lib-add` with no second name (a tool over the cable) is named after its part, as before.
- A name too long for the server's thousand bytes **ends after a whole mark**: the first cut left
  half a Chinese mark at the end, and the hook read its body as UTF-8 and answered nothing (`no_hook`).
  `tests/test_share_music.py::test_a_file_s_name_too_long_ends_after_a_whole_mark` pins both cuts (one
  inside a mark, one exactly after one); the decoder was run by hand on four shapes (inside a 3-byte
  mark, after one, inside a 4-byte mark, ASCII only).
- Tests: `tests/test_library.py::test_a_song_with_no_tag_is_named_after_its_file_on_the_phone`
  (Chinese name, a name with spaces and a newline, no name, a tag over a name);
  `tests/test_share_music.py::test_an_upload_carries_the_file_s_name_to_the_hook` and
  `::test_the_page_sends_the_file_s_name_with_an_upload`. `tests/lib_helper_stub.sh` splits the body
  the way the helper does. `ruff check` and `ruff format --check` clean.
- `sharehttpd` rebuilt for aarch64, warning-free: 24,872 → 25,744 bytes (`993ce530…`).
- 12:21 to 12:33, **on the pen, from RAM, through the pen's real hook**: a server from RAM with a
  library and a work folder in RAM was given the real hook's port (the old helper on the flash answers
  `bad_id` to a body with a tab before it touches anything, so the library could not change), and the
  hook's `lib-add.in` was read after each upload:

  | uploaded as `X-Filename` | the hook was handed |
  | --- | --- |
  | `%E5%B0%8F%E6%98%9F%E6%98%9F.mp3` | `kbtxohh4` TAB `小星星.mp3` |
  | `My+Song+2.MP3` | `fiytj7vy` TAB `My Song 2.MP3` |
  | (no header) | `fcc0yawt`, no tab |
  | `%E5%AD%A6%E7%8C%AB%E5%8F%AB+%E7%AC%AC2%E9%A6%96.mp3` | `2dttzk38` TAB `学猫叫 第2首.mp3` |

  The library on the flash: one line, mtime 11:50, before and after.
- 12:27 to 12:33, the batch's pre-flight (`pen-batches/music-5/check.sh`) run by hand from
  `/tmp/pen-batch/music-5` on the pen: a tone from sox and lame, a tag written by hand in front of it.
  The helper from RAM: no tag + `小星星 第二首.MP3` → title `小星星 第二首`; no tag + no name →
  `bbbbbb02`; a `TIT2` of `tagged song` + `别的名字.mp3` → `tagged song`. The server from RAM through
  the real hook: `kmyobpbz` TAB `小星星.mp3`; and with no name sent, `63k4logh` alone, no tab (a page
  from before this batch). The library on the flash the same before and after.
- **The batches that carry the helper were refilled, and the suite found the one I had left.** I
  refilled this feature's own (`music-1`, `music-4`: one file each, `lib_once.sh`) and meant to leave
  the other features' alone. The first whole run on the final tree, 12:36 to 12:48: **1441 passed,
  1 failed**, `tests/test_store.py::test_the_batch_carries_the_sources_and_the_hashes_come_from_git`:
  `storage-1` carries the helper too, cut from the source by its own `make.sh`, and its copy must be
  the source's. Its `make.sh` was run (one file; its pre-flight and its four hashes pinned to `1c292dd`
  untouched), `tests/test_store.py` 9 passed. The batches of the recorder and of the memos carry the
  server and the page of their own time, not the helper, and are not held to the source by any test:
  left as they were. The rule, the third time now: **a helper shared with other batches is refilled in
  every batch that carries it, whoever cut it.** `ruff check` and `ruff format --check` clean.
- **The order of the next three lines was wrong, and this is the record of it.** I read “1442 passed,
  1 skipped, exit 0” at 12:45 and took it for the run on the final tree, fast-forwarded the trunk at
  12:46 and applied at 12:47:59. That output was the end of the run **begun before `storage-1` was
  refilled** (the same file had been reused); the run on the final tree, begun 12:38, ended at 12:51
  with **1 failed, 1442 passed**: `tests/test_octave.py::test_a_stopped_sequence_is_done_under_its_own_t0`
  (three children still there when the sequence was asked for: `{'w': 35894, 'a': 35897, 's': 35895}`).
  The octave test reads none of the three files and the helper was not touched by the octave's; alone
  it passed three times (3.3 s, 1.7 s, 2.2 s) and `tests/test_octave.py` 75 passed on the trunk
  `ec473ce`; the Mac carried 42 parentless test stubs of 2026-12-16 at the time. A timing test's
  flake, the same family as the radio one. **But at the moment of the apply the whole suite had not
  been green on the tree that went to the pen**: the rule is the suite's end on the final tree, read
  from a file that run alone writes, then the merge, then the apply.
- 12:53 to 13:05, **the whole suite again, on the trunk as it stands (`ec473ce`), into a file of its
  own: 1443 passed in 709 s, exit 0** — nothing failed, nothing skipped. So the one failure above was
  the timing test's flake under load, and the tree on the pen is green as a whole; the record of the
  broken order stays above it.
- The trunk `poteto/next` fast-forwarded from `9f5e98e` to `83447a8` at 12:46 (`git merge --ff-only`).
- 12:46:40, the pen as it was: no share server, the three files the trunk's old ones (`605fcaf2…`,
  `4bb05e1d…`, `423de156…`), one line in the library, no `music-5` on it yet.
- 12:47, the pre-flight from the trunk (`TRANSPORT=usb tools/pen_batch.sh check music-5`: the Mac and
  the pen are on different networks today), the same four looks, passed.
- 12:47:59, **`tools/pen_batch.sh apply music-5`**: three files verified on the pen — `sharehttpd`
  `993ce530…` (25,744 bytes), `share-index.html` `ab711d25…` (20,327), `lib_once.sh` `cde87e8f…`
  (32,562). Backups of the three old ones in `/userdata/vibewand/pen-hub-bak/music-5/` and
  `pen-backups/music-5/`; **rollback `tools/pen_batch.sh rollback music-5`**, no restart needed: the
  hook runs the helper afresh and every 传歌 starts the server anew (a server already running keeps
  what it started with).
- 12:48 to 12:50, **through the live hook, on the real library, the way a page's upload goes**:
  `POST /lib-share-on` → `{"ok":true,"share":{"on":true,"url":"http://192.168.118.137/71242271/"}}`,
  the server on the pen's Wi-Fi address, the page 200 and carrying `X-Filename`; a tone of three
  seconds from sox and lame (no `TIT2`) uploaded to `<url>/music/api/upload` with
  `X-Filename: %E5%B0%8F%E6%98%9F%E6%98%9F%EF%BC%88%E9%AA%8C%E8%AF%81%EF%BC%89.MP3` →
  `{"ok":true,"id":"m20261218T124934","title":"小星星（验证）","artist":"","dur":3}` (whole-width
  marks, the capital `.MP3` off); `POST /lib-list` → two tracks, the new one `小星星（验证）`; the page's
  own `music/api/list` the same; `POST /lib-delete` → `{"ok":true}`, `POST /lib-share-off` →
  `{"ok":true,"share":{"on":false}}`, nothing on port 80. The library is one line again, the owner's
  `cb0ym81i`.

**Not done by a person:** a song uploaded from a phone after this batch and seen in the pen's list.
**Waiting for the owner:** the name of the song already on the pen (`m20261218T115048`, shown as
`cb0ym81i`): it is in no file on the pen, so the line is to be changed by hand once the owner says
what the song is called, or the song uploaded again.

**Checked, not a defect:** the helper reads a text frame's whole length after its encoding byte, so
the frame's closing zero (ID3v2.3 asks for one) comes along and is dropped on the way to the table. A
frame written **without** that zero gives one byte of the audio as the last mark of the title (seen
once in the pre-flight above before its hand-made frame got its zero). Every writer in reach ends the
text with the zero (`tests/test_library.py::id3_text`, and the files a phone sends), so nothing is
changed; a song from a writer that leaves it out would show a broken mark at the end of its name.

## The free room on the share page is in bytes (2026-12-18 13:31 to 13:56): “剩余 2.9 MB” on a pen with 2.86 GB free; fixed in the helper; ON THE PEN'S FLASH, batch `music-6`

The owner uploaded a song after `music-5` and read on the music tab “剩余 2.9 MB”. Read on the pen at
13:31: `df -k /mnt/sdcard` 3,010,902 KB in all, 2,998,105 KB free (1% used); the hook's `lib-list` said
`"free":2998105`; the library one line, `m20261218T133048 … 明天会更好 范唱 … 9632958` (the owner had
taken `cb0ym81i` off and uploaded again: the file's name on the phone is what the list shows now).

- **The cause, in three places that agree:** the page's one `size()` (shared by both tabs) divides by
  1,048,576; the recorder's list gives `"free"` in bytes from the server (`s_free_bytes`), so that tab
  is right; `docs/research/music.md` writes `"free":bytes` for `lib-list`. The helper sent what `df -k`
  says (`free_kb`): 2,998,105 kilobytes read as bytes are 2.9 MB. `tests/test_library.py` held it to
  `> 0` only, against the Mac's own `df`, so KB and bytes both passed. A unit mismatch of mine from the
  first day of the feature; not the space, not the upload.
- **Who else reads it:** the pen's own pages show no free room (`LibraryPage.qml`, `TrackListPage.qml`);
  `free_kb` beside this serves the room check `[ "$(free_kb)" -ge "$FREE_MIN" ]`, which is the helper's
  own comparison in kilobytes and is unchanged.
- The fix: `free_bytes()` beside `free_kb()` (the room × 1024), and `lib-list` tells that. **The pen's
  `busybox sh` does 64-bit arithmetic**, read on the pen before the fix was trusted: `2998105 * 1024` =
  `3070059520`, `9223372036854775807` whole — above the 2,147,483,647 a 32-bit shell would overflow at.
- The test, `tests/test_library.py::test_the_list_s_free_is_in_bytes_as_the_design_and_the_page_say`:
  a `df` of the test's own through the helper's `DF`, 2,000,000 KB free → `free == 2_000_000 * 1024`;
  10,000 KB free → `10_000 * 1024`. Red first: `2000000 != 2048000000`. `tests/test_library.py` 27
  passed; `tests/test_share_music.py` and `tests/test_share_httpd.py` 120 passed; `ruff check` and
  `ruff format --check` clean.
- **Every batch that carries the helper was refilled before the suite this time** (`cmp` against the
  source: `music-1`, `music-2`, `music-4`, `music-5`, `storage-1`, `unified-1`, the new `music-6` —
  all the same). `music-2` had been left with the server and the page of before `music-5` as well: its
  `make.sh` filled them from `unified-1` too.
- 13:49, the batch's pre-flight (`pen-batches/music-6/check.sh`) by hand from `/tmp/pen-batch/music-6`
  on the pen, the helper from RAM against the real library: `df` 2,998,105 KB free → the helper says
  `free = 3070059520`, **“剩余 2927 MB”** on the page; `library.tsv` the same before and after.
- 13:38 to 13:51, the whole suite on `6b8afc2`, into a file of its own (`/tmp/fu-probe/suite-free-unit.txt`):
  **1444 passed in 756 s, exit 0** — nothing failed, nothing skipped; one test more than the trunk's
  1443 (the new one). The run's own completion notice (`exec_55ce0d13`) and the file's time were matched
  before anything was merged.
- The trunk `poteto/next` fast-forwarded from `6786765` to `ec34291` at 13:52. The pen as it was at
  13:52:33: the helper the one of `music-5` (`cde87e8f…`), no `music-6` on it, one line in the library.
- 13:53, the pre-flight from the trunk (`TRANSPORT=usb tools/pen_batch.sh check music-6`): the same
  numbers, passed.
- 13:53:44, **`apply music-6`** (tied to the check with `&&`): one file verified on the pen, `lib_once.sh`
  `533e30f8…`. The old one in `/userdata/vibewand/pen-hub-bak/music-6/` and `pen-backups/music-6/`;
  **rollback `tools/pen_batch.sh rollback music-6`**, no restart.
- **The server the owner had opened at 13:29 was gone before the apply**, and not because of it: the
  hook's last requests are `lib-add.in` and `lib-delete.in` at 13:30 (the upload and a delete), no
  `lib-share-off` ever came, and `sharehttpd` leaves after ten minutes without a request (its idle
  time, 600 s): it went at about 13:40. Seen alive at 13:39, gone at 13:55.
- 13:55 to 13:56, **through the live hook, over the pen's Wi-Fi address**: `POST /lib-share-on` →
  `{"ok":true,"share":{"on":true,"url":"http://192.168.118.137/15616403/"}}`, the page 200; the music
  tab's `music/api/list` → `"free":3070059520` = **“剩余 2927 MB”** by the page's own sum
  (`free / 1048576`); the recorder tab's `api/list` on the same page → `"free":3070059520`; both equal
  `df`'s 2,998,105 KB × 1024. `POST /lib-share-off` → `{"ok":true,"share":{"on":false}}`, nothing on
  port 80. The library one line before and after, the owner's `明天会更好 范唱`.

**Not done by a person:** the figure seen on a phone's screen after this batch (the page's sum was
done by hand from the same number the page is given).

## The keys by a finger and the sound to the microphone (2026-12-19 15:04 to 15:45): the first engine read a held 音量减 as the other key, corrected; the sound pipe is 456 ms

The owner wrote “可以上笔测试了”. The pen was read before anything was done to it: nobody was playing or recording, the stock app was the wrapper's child (wrapper 759 under `sg_launch.sh`, app 907), the newest backup was `music-6`, and the three files the batch shares with other sessions were as the day before (`pen_cmd.sh` 68810245, `CastleHome.qml` b30ea6cd, `dict_once.sh` 19e83ed1). The trunk had moved by ten commits (music-5 and music-6): merged as 25fa4d5, the whole suite on that tree 1759 passed and 1 skipped in its own file, the pre-flight passed on the pen's RAM at 15:23, and the trunk was fast-forwarded to 25fa4d5. The batch was not applied then: two probes of `games.md` §13 were run first, and one of them found the engine wrong.

**P2, the sound pipe (15:11, the pen at 86 %).** `tools/pen_sound_pipe.sh` plays a click on every beat of a 100 BPM score with `latency=0` while the pen's own microphone records; the watcher notes the capture's position against the wall clock and every state the engine writes. 16 of 16 clicks heard: the sound reaches the microphone a median **456 ms** after the engine's clock says so, spread 2.7 ms (452 to 461). With `aplay`'s buffer at 200, 80 and 40 ms (the owner had lowered the volume to 30 %; those clicks are 80 to 140 counts over a room of 20 to 40) the takes give 452, 444 and 454: the time is the pen's own audio chain. The record: `docs/evidence/2026-12-19T1511-soundpipe.txt`. So the default `latency` is 456 now, in the engine, the helper and the three rhythm pages (it was 150, a guess).

**P1, the keys by a finger (15:19 to 15:24: `tools/pen_key_watch.sh 300`, the owner's 23 presses).** 音量加 reads 8 to 11 counts. 音量减 reads 165 to 195: one reading of 173 to 195, then 165 to 170 for the rest of the hold. The channel falls in one reading and rises again in about four; the input layer told the same presses 0 to 99 ms after the channel changed, and said ESC once in the middle of a release. The record: `docs/evidence/2026-12-19T1525-keywatch.log`.

**What this changes.** The first engine put the boundary between the two keys at 171 counts, so every held 音量减 read as 音量加: in 节奏大师 both keys would have been one lane. The device tree read the same day (`/proc/device-tree/adc-keys`) gives each key one voltage, the one it reads when pressed (音量加 17000, 音量减 300000, the home key 624000, the menu key 987000, ESC 1310000 µV, a keyup at 1800000), and the kernel's `adc-keys` gives a reading to the nearest of them; 171 counts is 音量减's own voltage. The engine now does the same: to 90 音量加, to 262 音量减, to 458 the home key, to 653 the menu key, to 884 ESC, above that no key. `pengame` is rebuilt (f321d27d, 22,720 bytes), the finger's trace is a test of its own (the old boundary loses 音量减's note and hits the other key's; the new one hits each), and the tests that were written against the old bands use the finger's counts. Given the same two traces on the pen itself, from RAM, the old binary answers 31 and 31 and the new one 13 and 31 (`docs/evidence/2026-12-19T1540-finger-trace-on-the-pen.txt`). The hold and quit tests of the engine say `latency=150`, the number their presses were timed for.

**The fix's own suite (90036a1, 15:40 to 15:56, two other sessions' suites on the same Mac, load 9 to 11 on ten cores):** 1764 passed, 1 skipped, 1 failed, in its own file — `tests/test_radio.py::test_radio_state_goes_buffering_then_playing_and_the_sound_flows`, six frames of the scope's where 7 to 13 are wanted. Rerun at once, alone (15:56:25) and in its file (1 failed, 33 passed), it failed the same way under the same load. With no other suite running (quiet at 16:14:50): alone 3 of 3 passed (3.8, 3.4 and 5.0 s) and the file 34 passed. The test and everything it reads are the same bytes as the trunk's: nothing under `tests/test_radio.py`, `radio_*.sh` or `pentools` differs between 3966dc5 and 90036a1. So it was the load, and both results stand in the record.

`tools/pen_sound_pipe.sh` had pushed the engine's directory for the engine (only its `take-only` mode had run before), and the analyzer took a full-scale spike of the capture's own for the only click and called the real ones a silent room (a floor of 2000 counts; the pen's clicks peak near 1600 at 86 %): both mended, with tests, and the tool takes `aplay`'s own words to measure a buffer by. Below about 60 % volume its plain threshold is not enough.

**Not verified:** both keys pressed together (what the ladder reads then); the home, menu and ESC keys (in the device tree, probably not on the body); a round of the corrected engine on the pen (the pre-flight and the batch come next); anything played by hand; the voice plays' recognition of a child's voice.

## 2026-12-19 — 首页侧键直达（batch `homekeys-1`）和游戏（batch `games-1`）

- 16:05, **整套测试在合并后的主干树上跑完一遍**：1763 passed, 1 skipped, 0 failed
  （一次完整运行，读自该次输出末行）。合并 25fa4d5（games 入主干）+ f338411
  （poteto/homekeys）+ 13b8eb0（重灌 homekeys-1/games-1，pageCount 检查钉到六页）。
- 16:13:49, **games-1 上笔**：182 个文件逐一 sha256 校验；预检里引擎在笔上真跑完
  一段谱面（`"phase":"done"`）。笔上原本没有七个游戏页，合并后的首页带它们的卡，
  所以两批必须一起上，否则首页七张卡点了没反应。
- 16:15:50, **homekeys-1 上笔**：HomeKeys.qml 4439 字节（cb043320）、CastleHome.qml
  （e8207e38，六页合并版）、HomeTile.qml（477cae0a）三文件校验；备份在
  `pen-hub-bak/homekeys-1`、`pen-hub-bak/games-1`；回滚
  `tools/pen_batch.sh rollback homekeys-1`、`rollback games-1`。
- 16:17, wrapper 重启：应用单实例，钩子 `{"ok":true}`（127.0.0.1:18791），
  **qml problems: 0**，面板在画（dpms On、VOP ACTIVE）。
- 布局证据（笔自己的 Qt 5.9 渲染，按住到六成时的样子）：按住音量加，首页翻到
  说与听页，语音速记卡点亮、卡片底部金线走到六成
  （/tmp/homekeys-hold-memo-pen.png）；按住音量减，常用页录音卡同样
  （/tmp/homekeys-hold-record-pen.png）。

**Not done by a person:** 真手按住音量加约 3 秒进语音速记、按住音量减约 10 秒进录音，
以及七张游戏卡各进一次——等人在笔上按过才算数。

## The games on the pen's flash with the corrected engine (2026-12-19 16:05 to 16:41): batch `games-1` a second time, after the home keys had brought the first version

**What happened while the fix was tested.** The trunk had been fast-forwarded to 25fa4d5 at 15:23, with the games as they were. The home-keys session took the pen to the trunk between 16:05 and 16:17 (its record is the section before this one): `games-1` at 16:13:49 with the first engine (62dfea11, which read a held 音量减 as the other key, and a latency of 150), `homekeys-1` at 16:15:50, a restart at 16:17, and the trunk fast-forwarded to 188b076. `last:lanes` in the pen's game database says that a round of 小星星 was started in 节奏大师 during that hour. At 16:21 the measured latency, 456, was kept in the pen's game database through the hook (`game-db`), so that the rounds of that hour were judged in time; it stays, for it is the default now.

**The tree that was merged.** The trunk's home-keys change (188b076) was merged into the games branch at 16:19 (f0e055b: one conflict, the two sections of this file). Its whole suite, 16:22:04 to 16:35:53, in its own file: **1769 passed, 1 skipped, 0 failed**; ruff clean. The trunk was fast-forwarded to f0e055b at 16:36, with nothing else on it.

**The write.** The first attempt, over USB at 16:36:37, was refused and wrote nothing: `dict_once.sh` is 62,940 bytes on the pen, over the USB limit, and `tools/pen_batch.sh` looks at a file's size before it looks for the Mac's backup, which had been there since 16:13. So the batch went over Wi-Fi (the pen on the home network with this Mac): `python3 -m http.server` on 9073, started for it and stopped after it, and `tools/pull_server.py` on 9072, the home-keys session's, still running. From 16:38:47 to 16:40:26: **182 files verified on the pen.** Five differ from what was there: `pengame`, `games_once.sh` and the three rhythm pages; the home, the dispatcher and the dictation helper are as the home-keys session left them.

**The restart, 16:40:45 to 16:40:54.** No round was running. The stock app was ended and the wrapper started it again in 9 s: one app, 28347, a child of 28344 under the wrapper 881 and `sg_launch.sh` 759, all in state S; the hook answers; preload goes to `CastleRoot.qml`; **qml problems: 0**; the panel is on (bl_power 0, dpms On, VOP ACTIVE). The volume was at 60 %.

**The engine on the flash** is f321d27d, and given the owner's two traces it answers 13 and 31, where the first engine answered 31 and 31. The record: `docs/evidence/2026-12-19T1640-games-1-on-the-pen.txt`.

**Backups and rollback.** `pen-hub-bak/games-1` on the pen and `pen-backups/games-1` on the Mac hold the three files from before the games (the home b30ea6cd, the dispatcher 68810245, the dictation helper 19e83ed1) and, because this was the batch's second apply, the first version of the 179 others. `rollback games-1` puts the home, the dispatcher and the dictation helper back as they were before the games and the games' files back to their first version; the pen as it stood at 16:17 comes back with `rollback games-1` and then `apply homekeys-1`.

**Open from this.** `tools/pen_batch.sh` should look for the Mac's backup before it judges a file's size: a second apply over USB of a batch that holds a file over 49 KB is refused for nothing. A change to a batch that is on the pen should go into a new batch, so that one command undoes it.

**Not verified:** everything by hand with this engine — the owner has the pen and RG1 to RG8 of `docs/brief.md` §12 are open; both keys pressed together; the home's held-key shortcuts (音量加 for three seconds opens 语音速记, 音量减 for ten opens 录音) beside a game page, whose menus hold a key to start; the voice plays with a child's voice; the latency of 456 by ear.

## The volume page of 设置 (2026-12-19)

The owner asked for a dedicated volume adjuster inside 设置 (“设置里面增加一个专门的调节音量的功能，便于我不知道怎么调节的时候进去调”), and the 设置 card now opens `VolumePage.qml`: − and + as 88 by 68 keys, the level as ten blocks and a number, 更多设置 pushing the stock settings page. The keys adjust on this page (`VolumeKeys.adjusts`: a tap of 音量减 quieter, of 音量加 louder; the page's absolute `setVolume` overrides the factory's own step) and nowhere else changed. The scale is the carved stock one: `configManager.volume` 0 to 10, `devManager.setVolume` ten times it, a 0–100 build stepped ten at a time, as RadioPage's pills do.

- **17:23:24 — volume-1 applied** (2 files: `VolumePage.qml`, `CastleHome.qml`; the pen's home before it differed from the trunk's by exactly the tile line and its comment, diffed first hand). Evidence: `docs/evidence/2026-12-19T1723-volume-1-on-the-pen.txt`.
- **17:24 — app restarted through the wrapper**: app ×1, hook `{"ok":true}`, qml problems: 0, panel on.
- **17:26 — the page drawn by the pen's own Qt 5.9.4** (`tools/ui_preview/render_pen.sh 0 … '' VolumePage.qml`, from RAM, nothing under /userdata touched): the level reads **3** — the real `configManager.volume`, live. Evidence: `docs/evidence/2026-12-19T1726-volume-page-on-the-pen.png` (+ -4x).
- **Observed on the pen at 17:27:** `configManager.volume` 3 while `/userdata/databases/dictpen-Cf.ini` keeps `Volume=1` — the factory persists lazily, as with the radio's volume pill.

**Not verified by a person:** RV1–RV3 of `docs/brief.md` §13 — a finger on the 设置 card, − and + heard to change the sound, the keys tapped on this page, 更多设置 in and back, and whether the level survives an app restart (the pen render only proves the page loads and reads the live value).

## 2026-12-19（晚）— 按住直达并直接开始（batch `homekeys-2`）

- 你 18:0x 说：「我需要的是进入功能直接开始录音，不是只是进入功能的快捷键」。
- 实现：CastleHome 的 `openAndBegin` 在页面推上顶层后调它的 `beginByKey`；
  MemoPage.beginByKey 直接 startRecording（松开按键走页面自己的
  onTalkReleased → stopRecording 存稿；start 的 releasePending 接得住提前松手）；
  RecorderPage.beginByKey 直接开始，再点一下音量键或页面按钮结束。
- 18:2x，工作树分支全套测试：第三轮全绿（第一、二轮各挂一条不同的计时测试
  ——radio、games_once，各自单独跑都过，是套件自身负载抖动）；
  合并 d382278 后主干树一次全绿 **1783 passed, 1 skipped, 0 failed**（ detached
  运行自身的日志 EXIT=0）。
- 18:42:52, **homekeys-2 上笔**（USB 传输；三个 QML 各 10–18 KB，一段一次推完）：
  三文件 sha256 逐一与批内一致（CastleHome 4d7df58a、MemoPage b6f40e19、
  RecorderPage 16424c35），备份 `pen-hub-bak/homekeys-2`；回滚
  `tools/pen_batch.sh rollback homekeys-2`。volume 会话的设置卡原样保留。
- 18:44, wrapper 重启：应用单实例，钩子 `{"ok":true}`，**qml problems: 0**，
  面板在画（bl_power=0、dpms On、VOP ACTIVE）。
- 传输注记：Mac 的 en0 已脱离家中 Wi‑Fi（残留 192.168.50.171 地址），笔到
  Mac 不通，改走 USB——小批次本来就在 USB 的能力内。

**Not done by a person:** 按住音量加约 3 秒 → 语音速记打开即在听（说话，松手即存）；
按住音量减约 10 秒 → 录音打开即在录（再点一下停）——等真手按过才算数。

## 2026-12-19 19:04 — 按住反馈的那颗雷（batch `homekeys-3`）

- wifi-icon 会话在笔上日志里发现（17:22:49）：`CastleHome.qml:443
  ReferenceError: homeKeys is not defined` —— onHoldStarted 引用的
  `homeKeys` 是 HomeKeys.qml **内部**的 id，CastleHome 里的实例没有 id，
  运行时解析不到：按住会开页，但翻页和点亮的反馈抛错。三批已上笔的首页
  （homekeys-1/2 和 volume-1 的版本）都带着它；qml problems: 0 查不出它
  （它是运行时句柄错误，不是加载错误）。
- 修复：实例声明处加 `id: homeKeys`（6fcea44），静态测试钉住 id 行；
  trunk 8590ffd 全套一次全绿 **1783 passed, 0 failed**（EXIT=0）。
- 19:04:58, **homekeys-3 上笔**（USB，一个文件 CastleHome.qml 17938 字节，
  sha256 c44bb991 与批内一致），备份 `pen-hub-bak/homekeys-3`；回滚
  `tools/pen_batch.sh rollback homekeys-3`。19:06 wrapper 重启：应用单实例、
  钩子 `{"ok":true}`、qml problems: 0、面板在画。

**Not done by a person:** 按住键时看到卡片点亮、金线走满、页面翻开而日志无
ReferenceError —— 等真手按过才算数。

**What volume-1 missed, and volume-2 mended (19:29:39).** The first apply shipped only the two files it changed; the pen still held the `VolumeKeys.qml` from before `adjusts`, the page's push logged "Cannot assign to non-existent property adjusts" (12 lines, 19:26:54–19:27:01) and the page would not come up — the owner read that as the settings page frozen. volume-2 carries `VolumeKeys.qml` beside the page and the home (its js needed nothing), applied 19:29:39, restart clean, the page drawn again by the pen's Qt, and no such line after the restart. Evidence: `docs/evidence/2026-12-19T1929-volume-2-on-the-pen.txt`. The lesson stands beside the refills: a batch carries every file the feature touches, and a batch on the pen is changed through a new small batch.

**The volume page came off the pen the same day (the owner's call).** The page worked after volume-2, and the owner, having tried it, asked “怎么设置进去就剩个音量设置了，还要再进更多才能进入其他设置？”, noted that the stock settings already has a volume row, and picked “回到原厂那页”: the 设置 card opens the stock settings again, the volume page and its test are gone from the tree (the ui_preview harness keeps the configManager/devManager injection and the showVolumeSlider stub — they serve any page render), and the pen goes back through a new small batch, volume-3 — volume-2's own rollback would have restored the bytes of an older hour (homekeys-4 went to the pen after it), the same trap the games engine walked into. The batch sets the keys and the home to the trunk's and removes the page; trunk and pen carry the same bytes again; the honest ending of RV1–RV3: the finger test that mattered was the owner's, and its answer was to undo the placement.

## 2026-12-19 20:20 — 录音的按住改五秒（batch `homekeys-4`）

- 你 19:1x 说：「录音功能，改成长按 5 秒。改完之后可以合主干，推笔」。
- HomeKeys.qml 的音量减目标 95→50 百分秒（从原厂"长按"时刻起算，手感约五
  秒，和 16:15 那次的量法一致）；文档、测试跟着改（行为测试 49 挂 / 50 过）。
- trunk 11ef16e 上全套一次全绿 **1784 passed, 0 failed**（EXIT=0；前一轮
  share_music 一条计时抖动，单独跑通过）。期间 wifi-icon 会话把 wifi-icon-2
  推上 origin/main（ba2158b）——HomeKeys.qml 在两树间零差异，批内字节即
  全绿套件验过的字节。
- 20:20:12, **homekeys-4 上笔**（USB，一个文件 4499 字节，sha256 64c4e675
  一致），备份 `pen-hub-bak/homekeys-4`；回滚
  `tools/pen_batch.sh rollback homekeys-4`。重启 qml problems: 0，面板在画。

**Not done by a person:** 按住音量减约五秒进录音并已开录——等真手按过才算数。

**20:38:37 — volume-3 put the ending on the pen.** Applied from the trunk after the 20:38:14 green run (1772 passed, 0 failed) on the merge of the revert with homekeys-4 and wifi-icon-2: the pen's `VolumeKeys.qml` and `CastleHome.qml` are the trunk's bytes (b792bb16 / 378ff211), `VolumePage.qml` and its qmlc are removed by the batch's post.sh, restart clean, no assigns-warning from the page since. The 设置 card opens the stock settings again. Evidence: `docs/evidence/2026-12-19T2038-volume-3-on-the-pen.txt`.

**00:04:00 (2026-12-20) — hotspot-1 is on the pen: the pen as a hotspot of its own.** The hotspot of `poteto/hotspot` (2026-12-16) was brought up to date on a branch of its own and merged (451b7f8) after one green run on the merged tree (1790 passed, 0 failed, 23:44:58 to 00:00:01). From RAM the evening before, at 23:19: a Mac joined `TR205-6031` in nine seconds, opened the page, took a memo whose sha1 is the pen's (9360 bytes), got a 404 on a wrong address, and `ap-off` had the pen back on its Wi‑Fi in one second. The batch wrote three files (the helper, the dispatcher with the trunk's lines and `ap-*`, the recorder page with the hotspot's three lines); the app was restarted through the wrapper (qml problems: 0, the panel drawing). Through the hook afterwards (00:06 and 00:07), the way the page asks: `ap-state` off, `ap-on`, the page and the list on `10.201.126.1`, a download equal to the file on flash, 404 on a wrong address, `ap-off`, the pen on its Wi‑Fi again after one second. `/userdata/vibewand/hotspot.key` is on the pen (20 bytes, mode 600). Rollback `tools/pen_batch.sh rollback hotspot-1`. Evidence: `docs/evidence/2026-12-20T0004-hotspot-1-on-the-pen.txt`; the page in its hotspot state, drawn by the pen's Qt from RAM: `docs/evidence/2026-12-19T2316-recorder-hotspot-on.png` (`docs/research/hotspot.md`, §4.6).

**Not done by a person:** 传到手机 on a pen that is on no Wi‑Fi (the three lines on the real screen) and 关闭热点; the owner's phone on the page after the fix of 6dee746. At home the pen is on Wi‑Fi and the button shares over it, as before.
