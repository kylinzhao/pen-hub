# Verification

A requirement of `docs/brief.md` section 3 is done only when it holds on the real pen or on the real server.
Every entry below carries its time on the dev Mac's clock (CST), what was measured, and the command or file
that reproduces it. An entry exists only after the check ran. Evidence files are in `docs/evidence/`, named
with the time they were taken.

## State at 2026-12-14 02:05

| # | Requirement | State | What is missing |
| --- | --- | --- | --- |
| R1 | Scan and look up | NOT VERIFIED | The function list is not on the pen. Its batch waits for the owner's confirmation and for adb, which wedged at 23:36. Then five words and one sentence scanned by hand, on video. |
| R2 | The function list is the home screen | NOT VERIFIED | The same batch. Nothing of the screen has run on the pen. Its pages can be captured with `tools/pen_render.sh` once adb is back. |
| R3 | 问百科 and AI 聊天 | NOT VERIFIED | The gateway and the hub run on the server since 01:32 and 01:33, with Hermes behind them. The pen has not been pointed at the gateway, and no question has been asked on the pen. How long the stock app itself waits (N2) is unmeasured. |
| R4 | Conversation translation | NOT VERIFIED | The gateway runs on the server, and faster-whisper heard a French sentence there in 1.9 s (01:39). Nothing on the pen. |
| R5 | Word book, history and the backend | NOT VERIFIED | The store, its routes, the pen's ingest route and the pages are built and on the server. The pages answer 503 until the owner sets a passphrase. The sync script is not on the pen. |
| R6 | Voice memos and the backend | NOT VERIFIED | Built and on the server. Not used on the pen. |
| R7 | Pushed read-aloud | NOT VERIFIED | Built and on the server. Not on the pen. |
| R8 | Online on the home server | NOT VERIFIED | The server half holds (next section). The pen half does not: the pen's `config.json` still names the dev Mac, and the pen reached the server's hub only by discovery. |
| R9 | The brain is down | NOT VERIFIED | Built into the hub (28 s) and into the gateway (the failure sentence), each proven against fakes. Not on the pen. |
| R10 | Read a line through the camera | NOT VERIFIED | Built. The camera's field of view on real text is unmeasured, and the helper is not on the pen. |

`uv run pytest`: 475 passed at 01:43 on the integration branch at `9678bfe`, with two checks left out because
they need the owner's ruling:

- `tests/e2e/test_ask.py::test_a_long_answer_is_spoken_whole_and_never_truncated` asks for a 200-character
  answer to be spoken whole. The 80-character cap of R3 cuts it, so it is red by design.
- `tests/e2e/test_launcher.py::test_an_id_that_names_nothing_the_hub_knows_is_ignored[launcher:capture]` lists
  `launcher:capture` among the ids the hub must ignore. 识图朗读 is built now, so the hub answers it.

The trunk `poteto/next` was last green with 138 passed and holds only the research.

## The server (R8, server half)

All of it ran on 192.168.50.203 through Hermes with `scripts/hermes_run.py`. A run is VERIFIED when the
script arrived unchanged, by its own SHA-256, and its output came back with the right SHA-256. The raw
outputs are the `203-*.txt` files in `docs/evidence/`. Read the state of the server at any time with
`uv run python scripts/hermes_run.py script deploy/203/status.sh`.

**Deployed, 01:32:55.** `scripts/deploy_203.sh`: VERIFIED, 95.3 s. Release `3aea948f2f82` (the hub, the
launcher bridge, the lookup store, 识图朗读 and the gateway). The certificate set was made there: root CA
`VibeWand Local Revival Root CA`, valid to 2036-12-10, SHA-256 fingerprint
`29:F2:FF:AD:93:60:D5:29:E6:E6:E6:79:47:76:CA:4D:D6:9A:24:84:E6:BF:81:1D:D2:13:BD:67:C0:15:97:02`
(`docs/evidence/2026-12-14T0141-203-root-ca.txt`).

**Every port and both services, 01:34:03.** `docs/evidence/2026-12-14T0134-203-status-first-deploy.txt`:

```
launchd: com.zhaoliang.pen-hub.hub pid=79422 last-exit=0
launchd: com.zhaoliang.pen-hub.gateway pid=79428 last-exit=0
tcp: *:443 *:80 *:8766 *:8780 *:8783 *:8790 udp: *:8767
hub /healthz: {"hermes": "ok"}
gateway probe: HTTP 204
gateway health: {"ok":true, ... "asr_backend":"sensevoice","llm_configured":true, ...}
```

**They come back on their own, 01:35:47 to 01:36:44.** `deploy/203/restart_test.sh`, VERIFIED in 128.4 s
(`docs/evidence/2026-12-14T0136-203-restart-test.txt`). Both services were unloaded with `launchctl bootout`,
loaded again with `launchctl bootstrap` the way launchd does it at login, and then restarted the hard way
with `launchctl kickstart -k`:

| Step | Ports of ours listening | hub `/healthz` | Gateway probe |
| --- | --- | --- | --- |
| before | 443, 80, 8766, 8780, 8783, 8790, and 8767 on UDP | `{"hermes": "ok"}` | 204 |
| after `bootout` | 0 | | |
| after `bootstrap` (01:36:16, hub pid 80777, gateway pid 80779) | all six, and 8767 on UDP | `{"hermes": "ok"}` | 204 |
| after `kickstart -k` (01:36:44, hub pid 80982, gateway pid 80990) | all six, and 8767 on UDP | `{"hermes": "ok"}` | 204 |

This is not a reboot of the server. A reboot would also bring back the other services there, which nobody
should restart for this project.

**The second deploy, 01:50 to 01:53, failed twice and was repaired by hand.** With the parent's backend in
it, the deploy script stopped at `launchctl bootstrap` with exit 5, once for the hub and once for the
gateway: `launchctl bootout` returns before launchd has let the service go. Hermes then ran the script a
second time on its own and loaded the gateway by hand. The runner's verdict was NOT RUN, as it should be.
The read-only status script afterwards, 01:55:41, found release `d38dc482f7d7` with both services loaded
and **the pen connected to the server's hub, battery 100%**
(`docs/evidence/2026-12-14T0155-203-status-second-deploy.txt`). The pen found that hub by discovery. The
script now waits for launchd and asks Hermes for one run and no remedy (`afb6c85`).

**The fixed script passed on its own, 01:58 to 02:02.** `scripts/deploy_203.sh`: VERIFIED, 240.9 s.
Release `afb6c85dc2ac`, which was `d38dc482f7d7` before. The hub answered `/healthz` 12 s after it was
started. `docs/evidence/2026-12-14T0202-203-status-third-deploy.txt`:

```
release afb6c85dc2ac 2026-12-14 02:02:06
launchd: com.zhaoliang.pen-hub.hub pid=90858 last-exit=0
launchd: com.zhaoliang.pen-hub.gateway pid=90877 last-exit=0
tcp: *:443 *:80 *:8766 *:8780 *:8783 *:8790 udp: *:8767
hub /healthz: {"hermes": "ok"}
hub /api/status: {"pen_connected": true, "battery": 100}
hub / : HTTP 503
gateway probe: HTTP 204
```

`hub / : HTTP 503` is the parent's backend saying that no passphrase is configured. It stays so until the
owner chooses one; the brief leaves that to the owner.

Not yet done on the server: R8 asks for R1 to R7 to be spot-checked after a restart, and none of them has
run on the pen yet.

## What is on the pen now

Read over USB adb, 2026-12-13 22:36 to 23:36, with nothing written to its flash.

- 22:36 The pen was in stock mode. `/etc/hosts` had no revival block, the CA bundle was the factory file
  (233,394 bytes). `/userdata/vibewand/config.json` named the dev Mac's address of that hour, `192.168.50.170`.
- 23:02 `/userdata/databases/dictpen-DATA.db` was 90,112 bytes with ten rows in `history_table`. A copy
  reached the Mac over Wi-Fi with sha256 `a98227c7ae48…`, and `tests/fixtures/pen_lookups.json` holds it.
  Reproduce: `adb shell 'curl --data-binary @/userdata/databases/dictpen-DATA.db
  http://<mac>:9072/dictpen-DATA.db'` with `tools/pull_server.py` running, then
  `sqlite3 dictpen-DATA.db 'select count(*) from history_table'`.
- 23:19 The pen was switched to wand mode with a flag in RAM (`/tmp/vibewand_cmd_wand`). It is still in
  wand mode with the upstream screen.
- 23:36 adb lost the pen. The USB device is still enumerated and the pen answers on Wi-Fi, so adbd is
  wedged. Only a replug brings it back. Nothing was transferred over 50 KB before it.
- 01:39:32 The hub the first session had left on the dev Mac (8766 and 8788) was stopped, so that only the
  server's hub answers the pen.
- 01:55 and 02:02 The server's hub reports the pen connected, battery 100%.

Three batches are filled and none is applied. Each needs the owner's confirmation: `launcher-1` (the
function list screen), `services-1` (the wrapper with log rotation, the lookup sync and the camera helper,
and `config.json` naming 192.168.50.203), and `revival-1` (`/etc/hosts`, the CA bundle and two trust
files, pointing the factory app's six Sogou hostnames at 192.168.50.203).
`tools/pen_batch.sh plan|check|apply|rollback <batch>` names the files, backs up on the pen and on the Mac,
and rolls back in one command.

## Measurements that no requirement asks for yet

**The pen's voices are women's.** 23:02 on 2026-12-13. Two WAVs the pen had synthesized itself were pulled
from its RAM: `/tmp/vw_tts.wav`, written by the wand daemon at 21:36, and `/tmp/tts_tmp.wav`, written by the
factory app at 22:19.

```
uv run python scripts/wav_pitch.py docs/evidence/2026-12-13T2302-wand-mode-speech.wav docs/evidence/2026-12-13T2302-stock-speech.wav
2026-12-13T2302-wand-mode-speech.wav: 3.47 s, 99 voiced frames, median pitch 222 Hz (middle half 175 to 256 Hz)
2026-12-13T2302-stock-speech.wav: 0.94 s, 23 voiced frames, median pitch 225 Hz (middle half 164 to 232 Hz)
```

An adult woman's speaking voice sits around 165 to 255 Hz, a man's around 85 to 155 Hz. The brief asks that
someone listen once as well; that has not happened.

**faster-whisper on the server.** 01:39. `deploy/203/probes/k_whisper.sh`, VERIFIED in 131.5 s
(`docs/evidence/2026-12-14T0139-203-whisper-french.txt`). A 2.34 s French sentence spoken by the server's
own voice Thomas: the `base` model loaded in 33.7 s (the download included, the first time), the first decode
took 1.9 s and a warm one 1.3 s. It heard "Bonjour, je voudrais un verre d'éo." The server has `say` voices
for all four languages of R3 and R4: Tingting (zh), Samantha (en), Kyoko (ja), Thomas (fr).

**There is no framebuffer screenshot on this pen.** 23:19 to 23:21 on 2026-12-13. `/dev/fb0` reads as zeros
in wand mode with the screen lit: a full read is 221,184 bytes, its two halves have the same MD5 and only one
byte is non-zero. Weston composites on the GPU; `/sys/kernel/debug/dri/0/summary` shows the display
controller scanning out an AR24 buffer at pitch 704, and `/dev/mem` refuses to read that address. So the
brief's "read /dev/fb0" cannot produce a picture. `tools/pen_render.sh` renders a page of our own screen
with the pen's Qt off screen instead. The factory app's screens can only be captured with a camera.

**The camera works in wand mode and needs its lamp.** 23:23 and 23:24 on 2026-12-13. `tools/pen_capture.sh`
took three frames at 1.93 s intervals, each pushed to the Mac over Wi-Fi. With the lamp off a frame's mean
luma is 0.9. The frame the first session saved at 21:14,
`docs/evidence/2026-12-13T2114-camera-frame.png`, shows a bright band about 35 px tall across the middle:
the camera sees a thin strip in front of the tip. How much printed text fits in it is unmeasured.

**The Mac's own text recognition reads Chinese and English.** 23:15 on 2026-12-13.
`docs/evidence/2026-12-13T2315-ocr-sample.png` is one line of Chinese and English rendered by Chrome; macOS
Vision through PyObjC returned "小猫在花园里追蝴蝶。The quick" and "brown fox", both right, in 586 ms on
macOS 15.7.7. The gateway's recogniser ran on the server too: its status said `asr_backend: sensevoice` at
01:34. Vision itself was not exercised there.

**A fixed session header and a carried history work together on the home Hermes.** 23:59 to 00:01, twelve
runs: `docs/research/hermes-and-home-assistant.md`, its last section.

**The server and its operations channel.** `docs/research/hermes-ops-channel.md`, with the two lessons of
the first deploys at its end. The speech model is complete on the server, equal to the dev Mac's copies:
`model.int8.onnx` 239,233,841 bytes, sha256 `c71f0ce00bec…`; `tokens.txt` 315,894 bytes, sha256 `f449eb28dc56…`.
