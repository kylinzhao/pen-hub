# Stock-mode revival: 问百科 and 对话翻译

Source: `sogou-revival/` in vibe-coding-wand at commit `f41acac`, read
directly: `PROTOCOL_REPORT.md`, `sogou_revival_server.py` (1379 lines),
`pen_revival_ctl.py`, `generate_certs.py`. Line numbers refer to those files.

Tier 1 is this gateway running on the home server, with Hermes behind it. It
is nearly ready as committed. The gaps are listed in §6.

## 1. Why it can be revived

The pen's stock app hard-codes four Sogou domains. It embeds no certificate
pin and trusts the system CA bundle, and it resolves names through
`/etc/hosts`. So `hosts` entries plus a private root CA point all four at a
machine on the LAN. The offline layer (scan lookup, offline translation,
word pronunciation, offline TTS) never depended on them.

| Domain | Used for | State |
| --- | --- | --- |
| `test01.iot.sogou.com:80` | Connectivity probe; locks 问百科 and 对话翻译 when it fails | down |
| `tr.teemo.cn:80` | Token, 问百科 | down |
| `api.zhiyin.sogou.com:443` | Streaming ASR, translation, TTS | down |
| `dict.thanos.sogou:80` | ASR hot words | down |

## 2. Redirecting the pen

`pen_revival_ctl.py --enable-lan --ip <server>`:

1. Remounts `/` read-write and backs up `hosts` and the CA bundle to
   `/userdata/vibewand/factory_net_bak/` (lines 168-172).
2. Appends a marked block to `/etc/hosts` with the six domains (lines 33-40, 177-184).
3. Pushes the CA into `/etc/ssl/certs/ca-certificates.crt` and the OpenSSL hash files (lines 187-199).

`--disable` restores both files. `--status` is read-only.

**Gotchas found in the script at this commit:**

- **It cannot run as committed.** Line 72 reads `os.name`, and the file never
  imports `os` (imports at lines 17-27). The first ADB call raises
  `NameError`. Fix is one line.
- The default ADB path is `tools/platform-tools/adb.exe` (line 30). Pass `--adb`.
- **Both machines must hold the same `certs/` directory.** `ensure_certs`
  reuses `certs/` when the four key and certificate files plus the metadata
  exist, and otherwise generates a new CA (generate_certs.py:97-112). If the
  Mac generates one CA to install on the pen and the server generates another
  to serve with, every TLS request from the pen fails. Generate once, copy
  `sogou-revival/certs/` to the server.
- The server's address is written statically into the pen. The server needs a
  stable address.
- Ports 80 and 443 on the server must be free and bindable (privileged).

**Measured 2026-12-13**, from the Mac at 192.168.50.185 on the same LAN as the
server 192.168.50.203: TCP 80, 443, 8000, 8080, 8642, 8780, 8783 and others
refused the connection. Only 8787 answers, an unrelated Python file server
("写真库 · 内网"). So 80 and 443 are free today.

## 3. Endpoints the gateway answers

| Path | Answer | Line |
| --- | --- | --- |
| `GET/HEAD/POST /tr/wifi/test.do` | HTTP 204, which the pen reads as "internet available" | 959-969 |
| `GET/POST /api/token/zhiyin` | A token valid for one day | 1026-1038 |
| `GET/POST /api/little/timo/qa/config` | Preset questions | 1042-1055 |
| `GET/POST /api/little/timo/qa` | 问百科 answer | 1057-1078 |
| `WS /wss/asr/v1/streaming_recognize` | Streaming ASR | 1082-1226 |
| `POST /apis/mt/v1/translate_text` | Translation | 1230-1241 |
| `POST /apis/tts/v1/synthesize` | MP3 bytes | 1245-1270 |
| `GET/POST /free/asr/hot/words` | Hot words | 1022 |
| anything else | `{"code":200,"msg":"success","data":{}}` | 1273-1276 |

It listens on 80, 443, 8780 and 8783 at once. A busy port is skipped with a
printed notice and the others keep serving (1292-1325), so a taken 443 shows
up only as ASR never connecting.

## 4. 问百科

Order of decision in `answer_teemo_qa` (599-686):

1. **Intention by keyword** (589-596): 天气/气温/下雨 → `WEATHER`; a short
   list of greetings → `CHAT`; else `ENCYCLOPEDIA`.
2. `WEATHER` calls `https://wttr.in/?format=j1` with a 3 s timeout and **on
   any failure returns hard-coded weather, 22 °C and 晴间多云** (577-586).
   The question is never shown to the LLM.
3. Local arithmetic and clock answers.
4. The LLM, through `call_llm_text` with a **10 s timeout** (487-540).
5. Canned poems, a small built-in encyclopedia, the Wikipedia REST summary,
   then a canned "本地离线百科模式" reply.

The pen displays `data.answer.answer_text` and reads it through the TTS
endpoint. `data.answer` must be an object, not a string (PROTOCOL_REPORT §4.4).

The LLM call is `POST {OPENAI_BASE_URL}/chat/completions`, Bearer auth, not
streamed, `temperature 0.4`, `max_tokens 260`. The system prompt asks for 30
to 95 Chinese characters without Markdown.

Configuration comes from `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`
and `GEMINI_API_KEY`. A `host-bridge/config.json` beside the repository
overrides the base URL and the model and fills in a missing key (152-170),
so either keep that file absent or put the Hermes values there. The LLM path
runs only when the key is non-empty.

## 5. 对话翻译

- **Audio in:** the pen sends a config JSON frame, then raw 16 kHz S16 LE
  PCM as binary frames, then `"{}"` when the key is released.
- **Endpointing** is the server's: an energy VAD with RMS threshold 550,
  800 ms of trailing silence and a 15 s cap, always `single_utterance`
  (1098-1102). One decode, then `END_OF_SINGLE_UTTERANCE` and a close.
- **ASR:** SenseVoiceSmall int8 for zh, en, ja, ko, yue; faster-whisper
  `base` int8 for the rest; Gemini audio as a last resort (202-430).
- **Translation:** the LLM with an **8 s timeout**, then Google's free GTX
  endpoint, then a phrasebook that answers `[Offline EN] …` (689-740).
- **Speech:** edge-tts, else a Windows-only fallback.

**TTS fallback on Linux is a tone.** `_offline_sapi_or_tone_mp3` (763-855)
calls PowerShell's `System.Speech` and ffmpeg. Without PowerShell it
synthesizes a 0.35 s, 660 Hz sine, and failing that returns a silent MP3
frame. The text still appears on the pen. It is read only when edge-tts
reached `speech.platform.bing.com`.

## 6. Fit with Hermes

| Concern | Finding | What to do |
| --- | --- | --- |
| 10 s question timeout | Each Hermes request is a full agent run with its toolset; no fast path is documented | Measure first (experiment E1 in `../brief.md`). If over, raise the timeout or put a thin service in front of Hermes |
| Key | The LLM path needs a non-empty key; Hermes requires `API_SERVER_KEY` | Set `OPENAI_API_KEY` to the Hermes key |
| Model | `OPENAI_MODEL` must be a name Hermes accepts | Read it from Hermes `GET /v1/models` |
| Weather | Never reaches the LLM; fake data when wttr.in is unreachable | Patch the gateway or front it. Hermes can read a Home Assistant weather entity |
| Translation | 8 s timeout, and an agent run is too slow to interpret with | Use a fast translation model for this path, not the agent (E3) |
| TTS on Linux | A tone when edge-tts is unreachable | Measure edge-tts from the server (E2). If unreliable, add a Linux TTS |
| Conversation memory | Each question is one stateless request | Acceptable for 问百科 |

## 7. Running it on the home server

- `python -X utf8 -u sogou-revival/sogou_revival_server.py`. `--no-standard-ports`
  drops 80 and 443, which LAN mode cannot use.
- Needed at import: fastapi, uvicorn, httpx, numpy. Optional: `sherpa_onnx`,
  `faster_whisper`, `edge_tts`, and an `ffmpeg` binary. `DEFAULT_FFMPEG` is a
  Windows path; when it does not exist the code falls back to `ffmpeg` on `PATH`.
- The SenseVoice model must be at `host-bridge/models/sensevoice/`
  (`model.int8.onnx` ≈ 228 MB and `tokens.txt`). The download step lives in
  the install scripts (scripts/install_mac.sh:60-68), not in the server.
- Upstream ships `test_revival_server.py` (350 lines). It was not run in
  this session; running it on the Mac is the first baseline to capture.
- Co-locate with Hermes so the gateway can call `http://127.0.0.1:8642/v1`
  and Hermes never needs to listen on the LAN.

## 8. Measured fit, and the server is a Mac (2026-12-13, evening)

The home server 192.168.50.203 is a Mac with no Docker, and its Hermes now
answers on the LAN, so the concerns in §6 have numbers. The measurements are
in `hermes-and-home-assistant.md`, "Measured against the home instance".

| Concern from §6 | Measured | What to do |
| --- | --- | --- |
| 10 s question timeout | median 9.0 s over 9 questions, 2 past 10 s | Raise it once the stock app's own patience is measured on a real pen (brief §9, item 10) |
| Key | Enforced. No key or a wrong key is 401 | `OPENAI_API_KEY` is the Hermes key |
| Model | One model, `hermes-agent`. An unknown name is not rejected | `OPENAI_MODEL=hermes-agent` |
| Weather | Unchanged. The question never reaches the LLM | Patch or front the gateway |
| Translation | median 4.1 s over 3 sentences, inside the 8 s timeout | Hermes works as the translator. About 8 s to the first spoken word with edge-tts |
| TTS | edge-tts worked 5 of 5 from the same home network, measured on the other Mac | Keep edge-tts |
| Sessions | A request without a session header starts a new session | Have the gateway send `X-Hermes-Session-Id` |

Running it on that Mac:

- A launchd LaunchAgent, the way `ai.hermes.gateway` runs. No systemd, no container.
- On macOS 15 a normal user can bind 80 and 443 (measured on the other Mac).
  Ports 80, 443, 8780 and 8783 were free on the server.
- A co-located service calls `http://127.0.0.1:8642/v1`, so it does not depend
  on the server's LAN address staying the same.
