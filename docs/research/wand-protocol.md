# Wand protocol: `vibewandd` ↔ host

Source: vibe-coding-wand at commit `f41acac`. Paths are relative to that
repository. Two read-only sub-agents traced the Rust daemon and the Python
host-bridge line by line; the literals marked **(checked)** were re-read
directly afterwards.

This is the protocol pen-hub speaks. Anything the hub sends or expects must
be on this page or it does not exist on the pen.

## 1. The two pen modes are mutually exclusive

`pen-scripts/dicpen` is installed as `/userdata/system/dicpen` and started by
the factory `/oem/bin/sg_launch.sh` hook (dicpen:2-4).

| Mode | What runs | What the pen can do |
| --- | --- | --- |
| Stock (factory dictionary UI) | `/oem/bin/dicpen` plus `vibewandd --watch-return` (a hotkey watcher only) | Scan lookup, offline translation, 问百科 and 对话翻译 once the Sogou cloud is revived |
| Wand (HUD) | `/userdata/vibewand/vibewandd`, `penmoused`, `Main.qml` | Push-to-talk to a host, speech from the host, pen mouse |

In wand mode the wrapper has killed the stock app (dicpen:136-137). In stock
mode the main daemon is not running, so nothing listens for a host and
`tts_speak` cannot reach the pen. **A feature built on this protocol is
reachable only in wand mode.**

Switching:

- Wand → stock: flag `/tmp/vibewand_switch_stock`, daemon exit code `42`, or
  `vibewand_ctl.sh` writing `/tmp/vibewand_cmd_stock` (main.rs:938-941, ctl:21, ctl:34).
- Stock → wand: `vibewand_ctl.sh` writing `/tmp/vibewand_cmd_wand`, or the
  watcher seeing 4× VOL+ or 4× VOL− within 1.5 s, VOL− held ≥ 3.0 s, or
  pen-tip + VOL+ held ≥ 1.5 s (input.rs:110-118, 162, 182, 207, 213).
- Uninstall: delete `/userdata/system/dicpen` and reboot (`flash_pen.sh --uninstall-hook`).

## 2. Discovery and connection

- **Discovery (checked):** the pen sends one UDP datagram
  `{"magic":"VIBEWAND_DISCOVER"}` to port **8767** on `255.255.255.255`,
  `192.168.137.255`, `192.168.31.255` and its own subnet's `.255`, then waits
  450 ms (transport.rs:271-300). A host answers
  `{"magic":"VIBEWAND_HOST","port":<tcp>,"ip":"<optional>"}`; `port` defaults
  to 8766 and `ip` to the sender's address (transport.rs:307-318).
- **Connect order** (transport.rs:334-423): USB `127.0.0.1:8766` → the
  discovered address → hotspot gateway `192.168.137.1:8766` → addresses in
  `/userdata/vibewand/config.json` (`host_ip`, `host_ips`, `port`).
- **Framing (checked):** newline-delimited UTF-8 JSON over TCP, port 8766 by
  default (transport.rs:67-71; host-bridge/transports.py:68-69). One line can
  be up to 16 MB (a 60 s recording).
- On connect the pen sends `hello` at once. It sends `heartbeat` every 10 s
  and on a charging-state change. It never requires a reply.
- **No authentication on either port.** Any program on the LAN can be a host.
- Bluetooth: RFCOMM SPP channel 1, Linux only; Windows hosts dial the pen.

## 3. Pen → host

| `type` | Fields | Where |
| --- | --- | --- |
| `hello` | `device`, `transport` (`usb`/`wifi`/`bt`), `battery`, `charging`, `volume`, `mode` (`code_input`/`agent_chat`), `bt_mac` | main.rs:833-843 |
| `heartbeat` | `battery`, `charging`, `volume`, `mode`, `bt_mac` | main.rs:975-982, 1006-1013 |
| `ptt_start` | `mode` | main.rs:1772-1774 **(checked)** |
| `ptt_audio` | `mode`, `format` (`wav_s16le_16k`), `audio_b64` | main.rs:1798-1801 **(checked)** |
| `key_action` | `key` (`vol_up`/`vol_down`/`power`), `mode`, `action` | main.rs:1381-1386, 1497-1502 |
| `mode_change` | `mode` | main.rs:1830-1834 |
| `approval_reply` | `id`, `decision` (`allow`/`deny`) | main.rs:1851-1856 |
| `volume_change` | `volume` | main.rs:1616-1618 |
| `notify_settings` | `notify_on_complete`, `notify_on_approval` | main.rs:1639-1643 |
| `send_queued_now`, `delete_queued_msg`, `refresh_conversations` | none | main.rs:1583-1593, 1714-1716 |
| `switch_conversation` | `id`, `title` | main.rs:1700-1705 |
| mouse packets | key is `t`, not `type`: `{"t":"m","seq","active","dx","dy","lb","rb","click","wheel"}` | pen-mouse/src/config.rs:461-499 |

Push-to-talk is decided on the pen. Holding a volume key sends `ptt_start`;
releasing it sends **one whole WAV** as `ptt_audio` (16 kHz, mono, S16 LE,
44-byte header). There is no streaming and no host-side endpointing.

- PCM under 5120 bytes (160 ms) is dropped and `ptt_audio` is never sent
  (audio.rs:15, 122-126 **(checked)**).
- Capture stops at 60 s (audio.rs:14).
- **No "speech finished" message exists.** `tts_speaking` is only in the
  pen's internal HUD snapshot (main.rs:591, 944-949).

## 4. Host → pen

Every inbound line must carry `type`; the dispatcher is `handle_host_json`,
main.rs:1081-1286 **(checked)**. Unknown types are ignored silently.

| `type` | Fields | Effect |
| --- | --- | --- |
| `state` | `status`, `model`, `quota_pct`, `quota_label`, `focus`, `last_text`, `queued_text`, `conversation_title`, `quota_groups`, `conversations`, `notify_on_complete`, `notify_on_approval`, `mode`, `speak` | HUD state. An absent key keeps the pen's value; an empty string is ignored for `focus`, `last_text`, `model`, `quota_label`, `status`; `queued_text` and `conversation_title` are cleared by `""` or `null`. Non-empty `speak` is spoken at once. |
| `tts_speak` | `text` | The pen synthesizes and plays it with its own offline voice |
| `play_wav` | `audio_b64` | Plays a WAV as is, or wraps raw PCM as 16 kHz mono. MP3 is not decoded |
| `pcm_chunk` | `audio_b64` | Raw 16 kHz mono PCM into the live stream player |
| `play_chime` | `kind` | `complete`/`done`/`allow`, `approval`/`alert`, `deny`/`error`, else info |
| `approval_request` | `id`, `tool`, `summary`, `command`, `timeout`, `speak`, `chime` | Allow/deny modal that expires at `timeout` (default 45 s). Both `speak` and `chime` absent → the pen announces "请审批"; `speak: ""` → silent |
| `approval_clear` | `id` (empty clears any) | Closes the modal |
| `set_volume` | `volume` 0–100 | Persisted on the pen |
| `key_bindings` | `default_mode: {vol_up, vol_down, power}` | Applied and saved to `/userdata/vibewand/key_bindings.json` |
| `ping` | none | The pen answers `{"type":"pong"}` |

**Not implemented inbound** (do not expect them): stop TTS, reboot, screen
power, Wi-Fi config, free-form notification, return to stock.

On `hello`, host-bridge answers with a burst: `state`, `key_bindings`,
`set_volume`, then re-sends any pending approval (server.py:1543-1582 **(checked)**).

## 5. What the screen can show

The HUD (`pen-ui/Main.qml`) talks to the daemon over a loopback WebSocket on
`127.0.0.1:18765`. The host only shapes it through `state`.

- `focus` is the headline while not recording (Main.qml:158).
- `status: "running"` is the only status the HUD animates: pet state
  "running", title "Agent 运行中" (Main.qml:142, 166). `listening` comes from
  recording, `speaking` from TTS.
- `last_text` is the secondary line. `model` and `quota_label` are labels.
- There is no scrolling text area. A long answer can be **spoken**, not read.
- The pen strips glyphs its font lacks (`strip_unsupported_glyphs`), so emoji
  and rare characters disappear.

## 6. Keys and gestures

Three bindable slots: `vol_up`, `vol_down`, `power`. Defaults:
`vol_up = ptt_code_input`, `vol_down = ptt_agent_chat`, `power = ""`
(main.rs:280-295).

- Hold a volume key = push-to-talk in that key's mode. Hold both = cancel.
- The action strings the daemon handles itself: `ptt_code_input`,
  `ptt_agent_chat`, `toggle_mode`, `switch_stock`, `speak_status` (no-op),
  `approve`, `deny` (during a modal). **Any other string is forwarded to the
  host as `key_action`** (main.rs:1407-1511).
- Power key: short press turns the screen off; hold ≥ 2.5 s powers off.
- Pen-tip press is hard-wired to mouse mode and is not bindable.
- No double-press, pressure or touch-strip handling exists in the daemon.

Consequence: without changing pen firmware there are exactly two voice
buttons, and they are the two volume keys.

## 7. Audio on the pen

- **Microphone:** `arecord -q -D default -r 16000 -c 1 -f S16_LE -t raw`
  (audio.rs:28-46). Capture and playback never overlap by design (RK817
  codec): the player waits while a recording is active, up to 15 s
  (tts.rs:135-141).
- **Speech from text:** the daemon calls the stock Sogou TTS over Unix socket
  `/tmp/sgxserver.socket.tts` (gRPC `StreamingSynthesize`) with
  `language_code="zh-cmn-Hans-CN"` hard-coded (tts.rs:343-361).
  - Text is sanitized and **truncated to 140 characters** (tts.rs:247-268).
    Markdown characters are stripped and whitespace becomes `，`.
  - Jobs are queued. On failure a chime plays instead.
  - Only a Chinese voice is configured; behaviour for other languages is
    unverified.
- **Playback:** `aplay -q -D default` on a temp WAV (tts.rs:270-276).

## 8. What host-bridge does today

`host-bridge/server.py` (3074 lines) is the reference host.

- Transports: TCP 8766, UDP discovery 8767, mouse UDP 8768, HTTP API on
  `127.0.0.1:8765`. None authenticated.
- `ptt_audio` in `code_input` → ASR → typed into the focused window. On Linux
  typing is a silent no-op that reports success (win_input.py:701-709).
- `ptt_audio` in `agent_chat` drives **Antigravity** over its local HTTP API
  (agent_engine.py:91-135). `AgentChatEngine.ask` is never called and the
  config key `llm_provider` is read by nothing. **There is no existing
  voice → LLM → speech path.**
- ASR: sherpa-onnx SenseVoiceSmall (whole utterance, CPU, zh/en/ja/ko/yue)
  from `host-bridge/models/sensevoice/model.int8.onnx` (≈ 228 MB), or
  faster-whisper `base` int8. The model download lives in the install
  scripts, not in the code.
- TTS: `pen_offline` sends `tts_speak`; `host_edgetts` sends `play_wav`.
- It starts on a headless Linux server. Impossible there: typing, mouse
  injection, the Antigravity UI automation, Windows Bluetooth helpers.
- Useful HTTP routes: `POST /api/tts {text}`, `POST /api/test/ptt`,
  `GET|POST /api/key-bindings`, `GET /api/status`, `POST /api/state`.
- No handler registry: the inbound dispatch is an if/elif chain in
  `HostBridgeService.handle_pen_message` (server.py:1535-1701). The only seam
  is `WandTransportGateway`'s injected `on_pen_message` callback
  (transports.py:154-166).

## 9. Open: two hosts on one LAN

The pen connects to whichever discovery reply it reads first, and a
discovered address outranks the configured ones. A Mac running host-bridge
and the server running pen-hub would therefore race, unpredicatably.
Options, none tested: keep only one answering; make the server rely on
`host_ips` and stay silent on 8767 so it serves only when the Mac is off; or
change the pen. Settle with a real pen before relying on both.

## 10. If the pen firmware ever has to change

Inbound: one new `match` arm at main.rs:1081. A new push-to-talk mode needs an
arm in `handle_key_event` (main.rs:1434) and a variant in
`WandMode::as_str`/`from_str` (main.rs:374-389).

Build: `vibewandd` is pure Rust `std` with zero dependencies
(pen-daemon/Cargo.toml:1-10). Target `aarch64-unknown-linux-musl`, linker
`rust-lld` or `aarch64-linux-musl-gcc` (pen-daemon/.cargo/config.toml:1-3).
`flash_pen.sh` pushes prebuilt binaries unless given `--from-source`.

## 11. The screen: replacing the HUD with a function list

Read on 2026-12-13 from the pen (adb serial `47834a6b4c257c36`), from the
upstream QML, and from the user's own backup of the factory app
(`sogou-wand/backups/dicpen.factory.bin`).

### The HUD is one replaceable file

- `/userdata/vibewand/Main.qml` is the whole UI, with `PetAvatar.qml` and
  `assets/`. The wrapper runs `qmlscene --fullscreen Main.qml` under
  `QT_QPA_PLATFORM=wayland` and restarts it when it exits (dicpen:157-192).
- If `Main.qml` is missing, the wrapper execs the stock app instead
  (dicpen:40-43). That is the recovery path for a broken UI: remove the file.
- A compiled cache `Main.qmlc` sits beside the source (645 KB on this pen).
  Delete it when the source is replaced.

### Canvas and orientation

- Weston's `[output]` has `transform=270` in `/etc/xdg/weston/weston.ini` on
  the pen. The framebuffer `/dev/fb0` is 170×320, 32 bpp, stride 680, so a
  screenshot is 217,600 bytes.
- The upstream HUD opens a 320×170 surface and puts a 170×320 portrait
  container rotated 90° inside it (Main.qml:5-13, 303-312). Its fonts are 8
  to 10 px.
- **The official app lays out in 320×170 landscape coordinates**: title bar
  320×28, status bar 160×28, list cell 316×56, button radius 8. This is the
  orientation a conventional UI should use.

### The official home page

Recovered from the factory binary (zlib-compressed QML in its Qt resources),
`qrc:/sogou/qmls/pages/home/HomePage.qml`:

- A `SwipeView` of three pages. Each page is a `Row` of three `HomeButton`s:
  a 96×64 icon above a label, left margin 8, spacing 8, top margin 20. Page
  dots at the bottom. The title shows the clock.
- Items: page 1 查词典, 练口语, 生词本; page 2 历史记录, 对话翻译, 录重点;
  page 3 问百科, 设置.
- Tapping calls `PenSettings.pageStack.pushPage(PenSettings.page_xxx)`, which
  pushes that function's page. **Select first, then the function starts** is
  how the official UI works.
- Look, measured from the carved assets: background `#0B0B14`, home tiles
  `#23242E` (pill or rounded, each icon brings its own tile), cyan `#14E0FF`,
  magenta and yellow accents. Fonts on the pen are
  `/usr/share/fonts/notosanssc_regular.otf`, `notosanssc_bold.otf` and
  `gilroy_bold.otf`.
- 98 icons were carved from the binary (51 of 24×24, eight of 96×64). They are
  Sogou's; use them on the owner's own pen only.
- The stock app takes no command-line options: the binary has no
  `QCommandLineParser` and no option strings. An outside launcher can start it
  only at its home page.

### What the UI can ask the daemon to do

`handle_hud_action` (main.rs:1540-1732) accepts these `action` values over the
loopback WebSocket `ws://127.0.0.1:18765`:

| Action | Fields | Effect |
| --- | --- | --- |
| `set_mode` | `mode` | Switches to `code_input` or `agent_chat` when not recording, tells the host |
| `ptt_down` | `mode` (optional) | Starts a touch recording, in that mode |
| `ptt_up` | | Stops it and sends the WAV to the host |
| `switch_conversation` | `id`, `title` | **Forwarded to the host verbatim.** Also sets the HUD's conversation title and the headline "正在切换对话..." |
| `switch_stock` | | Leaves wand mode for the stock app |
| `set_brightness`, `set_volume` | `pct`, `volume` | Pen settings |
| `wifi_scan`, `wifi_connect`, `wifi_reconnect`, `bt_toggle`, `bt_scan`, `bt_connect_device` | | Radios |
| `approval_reply` | `id`, `decision` | Answers a modal |
| `send_queued_now`, `delete_queued_msg`, `refresh_conversations` | | Forwarded to the host |
| `poweroff` | | Safe power off |

So a function list needs **no change to the daemon binary**. The list is a
new QML file. It sets the mode with `set_mode` and talks with `ptt_down` and
`ptt_up`. It reaches the hub for anything else through `switch_conversation`,
whose `id` can name the function. The hub currently ignores that message.

### How to verify a new UI on the real pen

- **Screenshot:** read `/dev/fb0`. Use pieces under the 50 KB USB limit, or
  Wi‑Fi tftp.
- **Pre-flight:** the pen has `libqoffscreen.so`, so
  `QT_QPA_PLATFORM=offscreen qmlscene candidate.qml` can be tried first. It
  reports QML errors without touching the display. Not yet run.
- Available QML modules: QtQuick with Controls, QtWebSockets, QtGraphicalEffects,
  QtMultimedia, QtBluetooth, QtTest.

Mockups of three list styles and of a function page are in
`docs/design/launcher/`, rendered at 320×170.
