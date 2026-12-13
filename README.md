# pen-hub

A small service for a home server that gives a Sogou TR205 pen three things
over the house Wi-Fi: a voice assistant backed by [Hermes](https://hermesagent.com/docs/user-guide/features/api-server),
a voice memo button, and read-aloud of any text.

The pen needs the [vibe-coding-wand](https://github.com/DocWorkBox/vibe-coding-wand)
dual-boot firmware and must be in its wand (HUD) mode. pen-hub speaks the
firmware's host protocol: the pen finds the hub by UDP discovery, connects
over TCP, and sends each push-to-talk as one WAV.

**Status: running software.** The hub listens on the pen's ports, hears real
speech with SenseVoiceSmall int8 on its own CPU, talks to a Hermes API
server, files memos, and reads text aloud on the pen. The revival gateway
answers the stock app's dead Sogou cloud on a Mac, with 问百科 and 对话翻译
through the same Hermes. Not yet: the measured conversation with the real
Hermes and the real pen (`docs/brief.md` section 10, units U6 and U7), and
the pen pointed at the gateway.

## Run the checks

```sh
uv sync
uv run pytest            # contracts, the rig, the hub, the requirements
uv run ruff check . && uv run ruff format --check .
```

`tests/e2e/` holds one test per requirement and passes against the real hub.
One test loads the real speech model and transcribes the fixtures in
`tests/fixtures/asr/`; it skips with a clear reason when `models/sensevoice/`
has not been fetched. The gateway's checks, `tests/e2e/test_revival_*.py`,
start it on ephemeral ports with the fake Hermes and with edge-tts and
faster-whisper swapped for `sim/fake_speech.py`. Some of them start the real
`python -m pen_hub.revival` on free ports.

## Get the model

The speech recogniser needs two files, about 240 MB together, in
`models/sensevoice/`:

```sh
uv run python scripts/fetch_sensevoice.py models/sensevoice
```

The hub and the revival gateway both load them.

If the direct route is slow, send it through a proxy:

```sh
uv run python scripts/fetch_sensevoice.py models/sensevoice --proxy http://127.0.0.1:7897
```

The script downloads in parallel byte ranges and checks size and sha256
against the repository metadata. Outside mainland China, add
`--mirror huggingface.co`.

## Start the hub

From the directory that contains `models/`:

```sh
uv run python -m pen_hub
```

It prints one line when it is listening:

```
hub up: tcp=8766 discovery=8767 http=http://127.0.0.1:8788
```

- `tcp` is where the pen connects; `discovery` is the UDP port it broadcasts to first.
- `http` is the API door. `curl http://127.0.0.1:8788/healthz` answers
  `{"hermes": "ok"}` or `{"hermes": "down"}`: memos and read-aloud keep
  working either way.

Ctrl-C or SIGTERM stops it cleanly, no traceback, exit 0.

| Method and path | What it does |
| --- | --- |
| `GET /healthz` | Whether the Hermes adapter responds |
| `GET /api/status` | Whether a pen is connected, and its battery |
| `GET /api/memos` | The recent voice memos, newest first |
| `POST /api/memos` | File a memo, body `{"text": "..."}`, honours `Idempotency-Key` |
| `POST /api/speak` | Read `{"text": "..."}` aloud on the connected pen |

When `PEN_HUB_API_TOKEN` is set, every `/api/*` request needs
`Authorization: Bearer <token>`. The pen's own ports cannot carry a token;
that is the wire protocol's shape, not this hub's choice.

## Settings

Every field can be overridden with `PEN_HUB_<FIELD>` in the environment.

| Field | Default | What it is |
| --- | --- | --- |
| `bind_host` | `0.0.0.0` | Where the pen and the HTTP door listen |
| `tcp_port` | `8766` | The pen's TCP port |
| `discovery_udp_port` | `8767` | The pen's UDP discovery port |
| `http_port` | `8788` | The API door |
| `hermes_base_url` | `http://127.0.0.1:8642/v1` | Hermes' OpenAI-format API |
| `hermes_api_key` | (empty) | Hermes' bearer token |
| `hermes_model` | (empty) | The model name Hermes is asked for |
| `hermes_timeout_s` | `60.0` | One Hermes request is a full agent run, so this is long. It can only shorten a turn, never lengthen it past `turn_budget_s` |
| `turn_budget_s` | `28.0` | The one number that bounds a turn, from the question reaching the hub to the answer or the failure sentence leaving it. 28 keeps a turn under the 30 seconds a child waits (brief R3). The revival gateway's 问百科 waits the same number for Hermes |
| `answer_prompt` | (the text in `config.py`) | The first message of every Hermes request: who is holding the pen, how short to answer, and that the model never controls a device in the home |
| `answer_max_chars` | `80` | The most an answer may run to, after Markdown and emoji are removed. A longer answer is cut after a sentence ender. The default `answer_prompt` names 80, so change both together |
| `code_input_route` | `memo` | What a VOL+ push-to-talk does: `memo` or `agent` |
| `memos_path` | `data/memos.jsonl` | Where memos are appended |
| `api_token` | (empty) | When set, `/api/*` requires it |
| `revival_http_port` | `80` | The port the stock app's `tr.teemo.cn` and `test01.iot.sogou.com` come to, once `/etc/hosts` on the pen points them at this machine |
| `revival_https_port` | `443` | The same for `api.zhiyin.sogou.com` |
| `revival_companion_http_port` | `8780` | The gateway's second HTTP port. `/health` answers there too |
| `revival_companion_https_port` | `8783` | The gateway's second HTTPS port |
| `translate_timeout_s` | `15.0` | How long 对话翻译 waits for Hermes. Hermes needed 4.1 s for one translation |
| `whisper_model` | `base` | The faster-whisper model for the stock app's languages outside SenseVoice. A name is downloaded once from Hugging Face. A directory is read as it is |
| `ffmpeg_path` | `ffmpeg` | The program that turns what `say` read into MP3. A name is looked up on PATH |
| `revival_certs_dir` | `data/revival-certs` | The gateway's certificate set. A relative path resolves against the working directory |
| `revival_fail_texts` | four sentences | What the pen says when Hermes fails, by language code. 问百科 reads `zh`. 对话翻译 reads the target language, and `en` when it has no entry. Give it as JSON |
| `asr_model_dir` | `models/sensevoice` | Directory with `model.int8.onnx` and `tokens.txt`; a relative path resolves against the working directory. The revival gateway hears zh, en, ja, ko and yue with it too |
| `asr_num_threads` | `2` | ONNX threads per decode; a hub decodes one clip at a time |
| `asr_language` | `auto` | SenseVoice language hint; `zh` forces Chinese |

## Start the revival gateway

The gateway answers the cloud that Sogou switched off, so the stock app's
问百科 and 对话翻译 work again. It is upstream's `sogou_revival_server.py`
(vendor/sogou-revival, never edited) with our changes bound in at import by
`src/pen_hub/revival.py`. Each rebinding there names the upstream function and
the lines it replaces.

```sh
uv run python -m pen_hub.revival
```

It listens on 80, 443, 8780 and 8783 and prints one line:

```
[SogouRevival] Listening on HTTP=[8780, 80] HTTPS/WSS=[8783, 443] (host=0.0.0.0)
```

`curl http://127.0.0.1:8780/health` shows the recogniser it loaded and the
ports it bound. Ctrl-C or SIGTERM stops it with exit 0.

- **问百科** goes to Hermes with `answer_prompt`, and the reply is cut to
  `answer_max_chars`. When Hermes fails or takes longer than `turn_budget_s`,
  the pen gets one sentence from `revival_fail_texts` and reads it.
- **对话翻译** goes to Hermes with an interpreter prompt for the two languages
  the pen sent. When Hermes fails, the pen hears the failure sentence in the
  target language.
- **Speech** comes from edge-tts in a woman's voice. When that is unreachable,
  macOS `say` reads it in Tingting, Samantha, Kyoko or Amélie, if the Mac has
  the voice. The last resort is a tone.
- **Speech recognition** uses SenseVoice for zh, en, ja, ko and yue. The stock
  app's other languages go to faster-whisper. The first of them downloads the
  model from Hugging Face. From this network that took 346 s for the 75 MB
  `tiny` model.

Hermes is found through the same three settings as the hub: `hermes_base_url`,
`hermes_api_key` and `hermes_model`.

### Make the certificate set

```sh
uv run python -m pen_hub.revival --make-certs   # once, into data/revival-certs
```

Copy that directory to the server before its first start. Later the pen takes `revival_root_ca.pem` and the two `<hash>.0` files from it, because it must trust the one root CA that signed the server's certificate.

## Drive a hub the way the pen does

```sh
uv run python -m sim.fake_hermes --port 8642 --answer "现在是中午十二点。"
uv run python -m sim.pen_sim --discover --say "现在几点"
```

The simulated pen prints what a person at the pen would hear, and any line the
hub sent that falls outside the contract.

## Layout

| Path | What it is |
| --- | --- |
| `src/pen_hub/contracts/wand.py` | The wire contract, each shape citing the pen-daemon line it came from |
| `src/pen_hub/ports.py` | What the hub needs from the outside: speech-to-text, an agent, a memo store |
| `src/pen_hub/wav.py` | The WAV gate: the chunk table the pen's writer pads, and the shape the pen records |
| `src/pen_hub/sensevoice.py` | The speech-to-text port on SenseVoiceSmall int8 |
| `src/pen_hub/config.py` | Settings, overridable with `PEN_HUB_<FIELD>` |
| `src/pen_hub/__main__.py` | `python -m pen_hub` |
| `src/pen_hub/revival.py` | `python -m pen_hub.revival`. Imports the vendored gateway and rebinds in it what must change |
| `vendor/sogou-revival/` | Upstream's gateway, byte for byte. `UPSTREAM.md` holds the hashes. Never edited |
| `scripts/fetch_sensevoice.py` | Downloads the model, verifying size and sha256 |
| `sim/` | A simulated pen, a fake Hermes, a fake speech-to-text, a fake edge-tts and faster-whisper. Never imported by the hub |
| `tests/fixtures/asr/` | Three WAVs written by the pen's writer tooling, junk chunks included |
| `tests/contracts/` | The contract against cited upstream lines |
| `tests/sim/` | The rig proving it can pass a good host and fail a bad one |
| `tests/e2e/` | The requirements, each as a test that can pass or fail |
| `docs/brief.md` | The requirements and how to develop against them |
| `docs/research/` | What was read and measured: pen protocol, revival gateway, Hermes, Home Assistant |

## Decisions

- **Python 3.11.** The upstream firmware tools, Hermes, and the speech and
  text-to-speech libraries the hub will use are Python. A unit that needs a
  library adds it; so far that is sherpa-onnx and numpy for the recogniser.
- **Speech recognition runs on the hub's CPU, in a worker thread.** SenseVoice
  decodes a whole clip in one shot; the decode goes off the event loop the way
  the Hermes HTTP calls do, and one adapter decodes one clip at a time.
  Measured on the fixtures, ITN off is what transcribes the spoken words
  exactly (ITN on appends sentence punctuation), and the language hint is
  `auto`, so a stray English word still comes through. A 1.6 s clip decodes
  in about 35 ms, so the brain, not the recogniser, owns turn latency.
- **The revival gateway is vendored and never edited.** A reviewer can
  diff `vendor/sogou-revival/` against upstream, and `tests/test_vendor.py`
  fails when a byte moves. Our changes are bindings made at import by
  `src/pen_hub/revival.py`.
- **The pen is the oracle.** Contract shapes were transcribed from
  vibe-coding-wand at commit `f41acac` with a line citation, so a change
  upstream can be traced to the line that moved.
- **Speech is synthesized on the pen.** The hub sends text with `tts_speak`
  and the pen's own offline voice reads it. An answer is cleaned and cut to
  `answer_max_chars` first. The pen truncates at 140 characters, so the hub
  splits on sentence ends.
- **The hub carries the conversation.** Hermes' `/v1/chat/completions` is
  stateless, so the hub opens each request with `answer_prompt` and sends
  the earlier turns with each question.
