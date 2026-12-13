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
server, files memos, and reads text aloud on the pen. Not yet: the measured
conversation with the real Hermes and the real pen (`docs/brief.md`
section 10, units U6 and U7).

## Run the checks

```sh
uv sync
uv run pytest            # contracts, the rig, the hub, the requirements
uv run ruff check . && uv run ruff format --check .
```

`tests/e2e/` holds one test per requirement and passes against the real hub.
One test loads the real speech model and transcribes the fixtures in
`tests/fixtures/asr/`; it skips with a clear reason when `models/sensevoice/`
has not been fetched.

## Get the model

The speech recogniser needs two files, about 240 MB together, in
`models/sensevoice/`:

```sh
uv run python scripts/fetch_sensevoice.py models/sensevoice
```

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
| `turn_budget_s` | `28.0` | The one number that bounds a turn, from the question reaching the hub to the answer or the failure sentence leaving it. 28 keeps a turn under the 30 seconds a child waits (brief R3) |
| `answer_prompt` | (the text in `config.py`) | The first message of every Hermes request: who is holding the pen, how short to answer, and that the model never controls a device in the home |
| `answer_max_chars` | `80` | The most an answer may run to, after Markdown and emoji are removed. A longer answer is cut after a sentence ender. The default `answer_prompt` names 80, so change both together |
| `code_input_route` | `memo` | What a VOL+ push-to-talk does: `memo` or `agent` |
| `memos_path` | `data/memos.jsonl` | Where memos are appended |
| `api_token` | (empty) | When set, `/api/*` requires it |
| `asr_model_dir` | `models/sensevoice` | Directory with `model.int8.onnx` and `tokens.txt`; a relative path resolves against the working directory |
| `asr_num_threads` | `2` | ONNX threads per decode; a hub decodes one clip at a time |
| `asr_language` | `auto` | SenseVoice language hint; `zh` forces Chinese |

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
| `scripts/fetch_sensevoice.py` | Downloads the model, verifying size and sha256 |
| `sim/` | A simulated pen, a fake Hermes, a fake speech-to-text. Never imported by the hub |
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
