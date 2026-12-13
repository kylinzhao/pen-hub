# Verification

A requirement of `docs/brief.md` section 3 is done only when it holds on the real pen or on the real server.
Every entry below carries its time on the dev Mac's clock (CST), what was measured, and the command or file
that reproduces it. An entry exists only after the check ran. Evidence files are in `docs/evidence/`, named
with the time they were taken.

## State at 2026-12-14 00:05

| # | Requirement | State | What is missing |
| --- | --- | --- | --- |
| R1 | Scan and look up | NOT VERIFIED | The function list is not on the pen yet. It needs a write the owner has not confirmed, and five words and one sentence scanned by hand. |
| R2 | The function list is the home screen | NOT VERIFIED | Same write. `pen-ui/Main.qml` passes its syntax and behaviour checks on the Mac; nothing has run on the pen. |
| R3 | 问百科 and AI 聊天 answer from Hermes | NOT VERIFIED | The hub half is built on a branch and untested against the real pen. The gateway is still being built. |
| R4 | Conversation translation | NOT VERIFIED | The gateway is still being built. |
| R5 | Word book, history and the backend | NOT VERIFIED | The store and its routes are built on a branch. The backend is being built. Nothing has come from the pen yet. |
| R6 | Voice memos and the backend | NOT VERIFIED | Memos worked in the first session with the simulated pen. The backend is being built. |
| R7 | Pushed read-aloud | NOT VERIFIED | The kept list of pushed texts is built on a branch. Not on the pen. |
| R8 | Online on the home server | NOT VERIFIED | The server has its directory and the speech model. No service is deployed yet. |
| R9 | The brain is down | NOT VERIFIED | The hub gives up after 28 s with a spoken sentence in tests. Not on the pen. The gateway is being built. |
| R10 | Read a line through the camera | NOT VERIFIED | Being built. The camera's field of view on real text is unmeasured. |

`uv run pytest`: 242 passed at 23:55:36 on the integration branch, with one check left out
(`tests/e2e/test_ask.py::test_a_long_answer_is_spoken_whole_and_never_truncated`, red by design since it asks for a
200-character answer to be spoken whole, and editing it needs the owner's agreement). The trunk `poteto/next` was
last green with 138 passed.

## What is on the pen now

Read-only, 2026-12-13 22:36 to 23:36, over USB adb, with nothing written to its flash.

- 22:36 The pen was in stock mode, `/etc/hosts` had no revival block, the CA bundle was the factory file (233,394 bytes).
  `/userdata/vibewand/config.json` named the dev Mac's address of that hour, `192.168.50.170`.
- 23:02 `/userdata/databases/dictpen-DATA.db` was 90,112 bytes with ten rows in `history_table`. A copy reached the
  Mac over Wi-Fi with sha256 `a98227c7ae48…` and is what `tests/fixtures/pen_lookups.json` holds. Reproduce:
  `adb shell 'curl --data-binary @/userdata/databases/dictpen-DATA.db http://<mac>:9072/dictpen-DATA.db'` with
  `tools/pull_server.py` running, then `sqlite3 dictpen-DATA.db 'select count(*) from history_table'`.
- 23:19 The pen was switched to wand mode with a flag in RAM (`/tmp/vibewand_cmd_wand`). It is still in wand mode
  with the upstream screen.
- 23:36 adb lost the pen. The USB device is still enumerated and the pen answers on Wi-Fi, so adbd is wedged. Only a
  replug brings it back.

## Measurements that no requirement asks for yet

**The pen's voices are women's.** 23:02. Two WAVs the pen had synthesized itself were pulled from its RAM:
`/tmp/vw_tts.wav`, written by the wand daemon at 21:36, and `/tmp/tts_tmp.wav`, written by the factory app at 22:19.

```
uv run python scripts/wav_pitch.py docs/evidence/2026-12-13T2302-wand-mode-speech.wav docs/evidence/2026-12-13T2302-stock-speech.wav
2026-12-13T2302-wand-mode-speech.wav: 3.47 s, 99 voiced frames, median pitch 222 Hz (middle half 175 to 256 Hz)
2026-12-13T2302-stock-speech.wav: 0.94 s, 23 voiced frames, median pitch 225 Hz (middle half 164 to 232 Hz)
```

An adult woman's speaking voice sits around 165 to 255 Hz, a man's around 85 to 155 Hz. The brief asks that someone
listen once as well; that has not happened.

**There is no framebuffer screenshot on this pen.** 23:19 to 23:21. `/dev/fb0` reads as zeros in wand mode with the
screen lit: a full read is 221,184 bytes, its two halves have the same MD5 and only one byte is non-zero. Weston
composites on the GPU; `/sys/kernel/debug/dri/0/summary` shows the display controller scanning out an AR24 buffer at
pitch 704 from the GPU, and `/dev/mem` refuses to read that address. So the brief's "read /dev/fb0" cannot produce a
picture. `tools/pen_render.sh` renders a page of our own screen with the pen's Qt off screen instead. The factory
app's screens can only be captured with a camera.

**The camera works in wand mode and needs its lamp.** 23:23 and 23:24. `tools/pen_capture.sh` took three frames at
1.93 s intervals, each pushed to the Mac over Wi-Fi. With the lamp off a frame's mean luma is 0.9. With the lamp on
(`/sys/class/leds/camera-led/brightness`) the frame shows two lit spots. The frame the first session saved at 21:14,
`docs/evidence/2026-12-13T2114-camera-frame.png`, shows a bright band about 35 px tall across the middle: the camera
sees a thin strip in front of the tip. How much printed text fits in it is unmeasured.

**The Mac's own text recognition reads Chinese and English.** 23:15. `docs/evidence/2026-12-13T2315-ocr-sample.png`
is one line of Chinese and English rendered by Chrome; macOS Vision through PyObjC returned "小猫在花园里追蝴蝶。The
quick" and "brown fox", both right, in 586 ms for the first call, on macOS 15.7.7. The server runs macOS 13.6.9, where
this has not been run.

**A fixed session header and a carried history work together on the home Hermes.** 23:59 to 00:01, twelve runs:
`docs/research/hermes-and-home-assistant.md`, its last section.

**The operations channel and the server.** 22:40 to 23:53: `docs/research/hermes-ops-channel.md`. The speech model is
complete on the server: `model.int8.onnx` 239,233,841 bytes with sha256 `c71f0ce00bec…` and `tokens.txt` 315,894 bytes
with sha256 `f449eb28dc56…`, both equal to the dev Mac's copies (23:52 and 23:53).
