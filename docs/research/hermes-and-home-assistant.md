# Research Report: Hermes Agent + Home Assistant + Local ASR/TTS

## PART A — Hermes Agent (NousResearch/hermes-agent)

### A1. Starting the OpenAI-compatible API server
- Start: set `API_SERVER_ENABLED=true` in `~/.hermes/.env`, then run `hermes gateway`. Server announces "listening on http://127.0.0.1:8642". Source: https://hermesagent.com/docs/user-guide/features/api-server
- Default bind host: `127.0.0.1` (localhost only). Default port: **8642 confirmed** (`API_SERVER_PORT` default `8642`). Source: same URL
- `hermes gateway` is the process that hosts it; `hermes proxy` (default port **8645**, `--host 127.0.0.1`) is a separate OAuth-credential proxy, not the agent API. Source: https://hermesagent.com/docs/reference/cli-commands
- LAN listening: set `API_SERVER_HOST` (env) or `gateway.api_server.host` (config.yaml) to `0.0.0.0`. Source: https://hermesagent.com/docs/user-guide/features/api-server
- config.yaml block (accepted at `gateway.api_server:` / `gateway.platforms.api_server:` / `platforms.api_server:`): `enabled`, `port`, `host`, `key`, `cors_origins`, `model_name`, `max_concurrent_runs` (default 10, `0` disables), `history_tool_output_max_chars` (default 0). Env vars take precedence. Source: same URL

### A2. HTTP endpoints
Source for all: https://hermesagent.com/docs/user-guide/features/api-server
- `POST /v1/chat/completions` (OpenAI Chat format, **stateless**); `POST /v1/responses` (OpenAI Responses format, server-side state); `GET|DELETE /v1/responses/{id}`; `GET /v1/models`
- Runs: `POST/GET /v1/runs`, `GET /v1/runs/{run_id}`, `GET /v1/runs/{run_id}/events` (SSE), `/stop`, `/approval`, `/clarify`, `/resolve-unknown`
- Jobs CRUD: `/api/jobs`, `/api/jobs/{job_id}` + `/pause`, `/resume`, `/run`
- Sessions: `/api/sessions` (list/create), `/api/sessions/{id}` (get/patch/delete), `/api/sessions/{id}/messages` (`include_compacted`, `inline_images=false`), `/fork`, `/chat`, `/chat/stream`
- Health: `GET /health` returns `{"status": "ok"}` (also `/v1/health`); authed `/health/detailed`
- Discovery/extras: `GET /v1/capabilities` (flags incl. `chat_completions`, `responses_api`, `reasoning_streaming`, `session_key_header`), `GET /v1/skills`, `GET /v1/toolsets`, `GET /api/model/options` (`?refresh=1` forces probe); multi-profile routing via `/p/<profile>/v1/...`
- Differences from OpenAI: reasoning at `choices[0].delta.reasoning_content` / `choices[0].message.reasoning_content` (input opt-out `model_options.reasoning.enabled: false`); Responses emits spec-native `{"id": "rs_…", "type": "reasoning", ...}` items and `response.reasoning_summary_text.delta` events; `finish_reason: "cancelled" | "error"` instead of `"stop"`, iteration budget → `finish_reason: "length"` + `hermes.error_code: "iteration_budget_exhausted"`; tool-call items are always replayed `"status": "completed"` (server executes tools; never pending client-side); extra usage keys `usage.cache_read_tokens` / `usage.cache_write_tokens`; extras `runtime: {provider, model, route_source}` + `requested: {provider, model}`; custom SSE event `hermes.tool.progress` and `: ` keepalive comment every 10s; no file upload (`file`/`input_file`/`file_id` → `400 unsupported_content_type`); `previous_response_id` chaining + named `conversation` param (max 100 stored responses, LRU)

### A3. Authentication
- Header: `Authorization: Bearer <key>`. Source: https://hermesagent.com/docs/user-guide/features/api-server
- Env vars (in `~/.hermes/.env`): `API_SERVER_KEY` (required for every deployment incl. loopback), `API_SERVER_ENABLED`, `API_SERVER_PORT`, `API_SERVER_HOST`, `API_SERVER_CORS_ORIGINS`, `API_SERVER_MODEL_NAME`. config.yaml equivalents inside `gateway.api_server:` (`enabled`/`port`/`host`/`key`/`cors_origins`/`model_name`). Source: same URL
- Named-profile prefixes require that profile's own `API_SERVER_KEY` from `~/.hermes/profiles/<profile>/.env`. Source: same URL

### A4. Streaming and latency
- Full SSE on all turn endpoints (`stream: true`), run events at `/v1/runs/{id}/events`, `/api/sessions/{id}/chat/stream` (events `assistant.delta`, `assistant.commentary`, `tool.started/completed/failed`, terminal `run.completed/failed/cancelled`). Source: https://hermesagent.com/docs/user-guide/features/api-server
- **Each request is a full agent run** with the whole toolset (terminal, file ops, web search, memory, skills); tool progress streams inline as `hermes.tool.progress` (disable via `gateway.platforms.api_server.tool_progress_events: false`). No "fast path" is documented. Source: same URL
- `Idempotency-Key` header supported; changed identity → `409 admission_conflict`. Source: same URL

### A5. Tools and skills
- Yes — the API server executes tools server-side inside each run; `/v1/skills` and `/v1/toolsets` expose what's available. Source: https://hermesagent.com/docs/user-guide/features/api-server
- Skills live in bundled `skills/`, official `optional-skills/`, and community installs via `hermes skills install`; required file `SKILL.md` (optional `scripts/`, `references/`). Source: https://hermesagent.com/docs/developer-guide/creating-skills
- SKILL.md frontmatter: `name`, `description`, `version`, `author`, `license`, optional `platforms`; under `metadata.hermes:`: `tags`, `related_skills`, `requires_toolsets`, `requires_tools`, `fallback_for_toolsets`, `fallback_for_tools`, `config` (entries `key`/`description`/`default`/`prompt`, stored in config.yaml under `skills.config.<key>`), `blueprint` (`schedule`/`deliver`/`prompt`/`no_agent`), `required_environment_variables`, `required_credential_files`. Source: same URL
- Agent invokes via `skills_list()` / `skill_view`; tokens `${HERMES_SKILL_DIR}`, `${HERMES_SESSION_ID}` substituted on load. Source: same URL

### A6. Home Assistant integration
- Built-in catalog plugin **`homeassistant`** (official, in `NousResearch/hermes-official-plugins`); install `hermes plugins install homeassistant`. Source: https://hermesagent.com/docs/user-guide/messaging/homeassistant
- Env (`~/.hermes/.env`): `HASS_TOKEN` (required), `HASS_URL` (default `http://homeassistant.local:8123`), `HASS_HOME_CHANNEL`. Setting `HASS_TOKEN` auto-enables the `homeassistant` toolset + gateway platform. Source: same URL
- config.yaml: `platforms.homeassistant: {enabled, extra: {url, watch_domains, watch_entities, ignore_entities, cooldown_seconds: 30}}`. Source: same URL
- Entity control via 4 REST-backed tools: `ha_list_entities(domain?, area?)`, `ha_get_state(entity_id)`, `ha_list_services(domain?)`, `ha_call_service(domain, service, entity_id?, data?)`; WebSocket connection to HA subscribes `state_changed` (30s heartbeat, backoff 5s→10s→30s→60s); outbound messages use `persistent_notification.create` (title "Hermes Agent"); blocked domains: `shell_command`, `command_line`, `python_script`, `pyscript`, `hassio`, `rest_command`; entity pattern `^[a-z_][a-z0-9_]*\.[a-z0-9_]+$`. Source: same URL
- No MQTT and no MCP involvement documented for this plugin. Source: same URL

### A7. Memory / sessions
- `/v1/chat/completions` is stateless; `/v1/responses` chains via `previous_response_id` + `conversation` param. Source: https://hermesagent.com/docs/user-guide/features/api-server
- Headers: `X-Hermes-Session-Id` (transcript; rotates on `/new`), `X-Hermes-Session-Key` (stable per-user memory scope; max 256 chars; echoed back) — this is your per-device session-scoping mechanism. Reset: `DELETE /api/sessions/{id}` (IDs never reused). Source: same URL
- Cross-session recall: `session_search` tool over SQLite `~/.hermes/state.db` (FTS5); persistent memory files `MEMORY.md` (2,200 chars) and `USER.md` (1,375 chars) in `~/.hermes/memories/`, injected into the system prompt at session start; memory scoped per profile (`hermes -p work` → `~/.hermes/profiles/work/memories/`). Source: https://hermesagent.com/docs/user-guide/features/memory

### A8. TTS/ASR over the API
- **No TTS/ASR HTTP endpoints on the API server**; `text_to_speech` and `transcribe_audio` exist as agent tools (agent-callable during runs, not direct HTTP routes). Sole audio HTTP endpoint found: `POST /api/audio/tts-lease` (Desktop warm-up, body `{"lease": "<name>", "active": true|false}`). Source: https://hermesagent.com/docs/user-guide/features/api-server and https://hermesagent.com/docs/user-guide/features/tts
- TTS: 11 providers, default **Edge TTS**; config `tts.provider` in config.yaml; env `ELEVENLABS_API_KEY`, `VOICE_TOOLS_OPENAI_KEY`, `MINIMAX_API_KEY`/`MINIMAX_CN_API_KEY`, `MISTRAL_API_KEY`, `GEMINI_API_KEY`, `XAI_API_KEY`, `DEEPINFRA_API_KEY`; custom command backends via `tts.providers.<name>` (`type: command`, `command` template with `{input_path}`/`{output_path}`/...). STT: default **local faster-whisper** (`stt.local.model`: tiny/base/small/medium/large-v3/turbo), config `stt.provider`, fallback chain Nous Subscription → Local Whisper → whisper CLI/`HERMES_LOCAL_STT_COMMAND`. Source: https://hermesagent.com/docs/user-guide/features/tts

## PART B — Home Assistant

### B1. REST API
- Auth: `Authorization: Bearer TOKEN`; token created on your profile under **Security** (Long-Lived Access Token). Source: https://contributors.home-assistant.io/core/internals/rest-api/
- `GET /api/` → `{"message": "API running."}` (trailing slash required); `GET /api/config`; `GET /api/states`; `GET /api/states/<entity_id>`; `POST /api/states/<entity_id>` body `{"state": "25", "attributes": {...}}` (201 new / 200 existing, `Location` header); `DELETE /api/states/<entity_id>`. Source: same URL
- Service call: `POST /api/services/<domain>/<service>`, body is the action data e.g. `-d '{"entity_id": "light.kitchen"}'`; returns list of changed states; add `?return_response` for `service_response` (misuse → 400). Source: same URL
- Also: `POST /api/template` (`{"template": "..."}`), `POST /api/events/<event_type>`, `GET /api/stream` (SSE, `?restrict=state_changed,call_service`), `GET /api/history/period/<timestamp>` (`filter_entity_id` required), `GET /api/logbook/<timestamp>`, `GET /api/error_log`. Source: same URL
- Conversation REST endpoint exists: **`POST /api/conversation/process`**, request fields `text` (required str), `conversation_id` (opt), `language` (opt), `agent_id` (opt), `device_id` (opt), `satellite_id` (opt); response = `ConversationResult.as_dict()`. Source: https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/components/conversation/http.py

### B2. WebSocket API
- Endpoint `/api/websocket`. Handshake: server `{"type": "auth_required", "ha_version": "..."}` → client `{"type": "auth", "access_token": "ABCDEFGH"}` → `{"type": "auth_ok", "ha_version": "..."}` (failure: `auth_invalid` then disconnect). Commands carry `id` (increasing number, echoed). Source: https://developers.home-assistant.io/docs/api/websocket (redirects to https://contributors.home-assistant.io/core/internals/websocket-api/)
- `{"id": 18, "type": "subscribe_events", "event_type": "state_changed"}`; events arrive with `type: "event"` containing `event_type`, `data` (`entity_id`, `old_state`, `new_state`), `origin`, `time_fired`, `context`; unsubscribe `unsubscribe_events` with `subscription`; "`subscribe_entities` is more efficient for state tracking". Source: same URL
- **`conversation/process` WS command**: `type: "conversation/process"`, required `text: str`, optional `conversation_id` (str|null), `language`, `agent_id`, `device_id`, `satellite_id`; reply is `result.as_dict()` where `ConversationResult.as_dict()` → keys `response`, `conversation_id`, `continue_conversation`; the nested `response` is `IntentResponse.as_dict()` → keys `speech` (dict keyed `"plain"`/`"ssml"`, each `{"speech": ..., "extra_data": ...}`), `card`, `language`, `response_type` (`"action_done"`/`"error"`), optional `reprompt`/`speech_slots`, and `data` (`{"code": ...}` on error, else `{"success": [...], "failed": [...]}`). Sources: https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/components/conversation/http.py , https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/components/conversation/models.py , https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/helpers/intent.py
- **`assist_pipeline/run`** (source `websocket_api.py`): required `type: "assist_pipeline/run"`, `start_stage`, `end_stage` (stages `wake_word`/`stt`/`intent`/`tts`); optional `input` (dict, shape per start_stage — for `intent`: `{"text": str}` required), `pipeline` (str, default pipeline if omitted), `conversation_id` (str|null), `device_id` (str|null), `timeout` (int|float). Source: https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/components/assist_pipeline/websocket_api.py

### B3. TTS on a media player (short)
- Action `tts.speak`: target `entity_id` (TTS entity), data `media_player_entity_id`, `message`, optional `cache` (default True), `language`, `options` (`preferred_format`, `preferred_sample_rate`, `preferred_sample_channels`, `preferred_sample_bytes`, `preferred_bitrate`). Legacy `tts.say` targets legacy platform TTS. Source: https://www.home-assistant.io/integrations/tts/

### B4. Rate limits / polling (short)
- "Use push when the API supports it. Push … uses the fewest resources"; polling via `DataUpdateCoordinator`, example `update_interval=timedelta(minutes=1)`; per-platform `SCAN_INTERVAL = timedelta(seconds=30)` given as example; "Do not set it too low: it costs resources in Home Assistant, can overload the device, and can get users blocked by cloud APIs"; coordinator "only polls while at least one entity listens" and handles retries/backoff (`UpdateFailed(retry_after=...)` honored). Source: https://contributors.home-assistant.io/core/integrations/fetching-data
- For state tracking over WS, prefer `subscribe_entities` over `subscribe_events` (efficiency note). Source: https://contributors.home-assistant.io/core/internals/websocket-api/

## PART C — Headless Linux ASR/TTS options

### C1. sherpa-onnx SenseVoiceSmall int8
- Model `sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17` (zh/en/ja/ko/Cantonese); tarball served from the official sherpa-onnx releases. Sources: https://github.com/k2-fsa/sherpa-onnx , https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models
- Exact file sizes (HF API): `model.onnx` 937,617,178 B ≈ 894 MB; **`model.int8.onnx` 239,233,841 B ≈ 228 MB**; `tokens.txt` 315,894 B. Source: https://huggingface.co/api/models/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/tree/main
- Platforms: "x86, x86_64, arm64, arm32, riscv64" on Linux/macOS/Windows/Android/iOS, runs offline (no internet), no GPU required. Source: https://github.com/k2-fsa/sherpa-onnx

### C2. faster-whisper small
- CTranslate2 reimplementation of Whisper; "up to 4 times faster than openai/whisper for the same accuracy while using less memory"; int8 quantization supported on CPU. Source: https://github.com/SYSTRAN/faster-whisper
- `Systran/faster-whisper-small`: `model.bin` 483,546,902 B ≈ **461 MB** (CT2 fp16) + tokenizer. Source: https://huggingface.co/api/models/Systran/faster-whisper-small/tree/main
- CPU benchmark: "small" model, i7-12700K 8 threads, faster-whisper int8 batch 8 = 51s for 13-min audio. Source: https://github.com/SYSTRAN/faster-whisper

### C3. Kokoro TTS / Piper for Chinese
- **Kokoro**: "open-weight TTS model with 82 million parameters", Apache-2.0; Mandarin via `lang_code` `'z'` requiring `pip install misaki[zh]`; weights `kokoro-v1_0.pth` 327,212,226 B ≈ 312 MB; Chinese voices per official `VOICES.md`: `zf_xiaobei`, `zf_xiaoni`, `zf_xiaoxiao`, `zf_xiaoyi`, `zm_yunjian`, `zm_yunxi`, `zm_yunxia`, `zm_yunyang`. Sources: https://github.com/hexgrad/kokoro , https://huggingface.co/api/models/hexgrad/Kokoro-82M/tree/main , https://huggingface.co/hexgrad/Kokoro-82M/raw/main/VOICES.md
- **Piper**: `rhasspy/piper` archived 2025-10-06, now read-only; development moved to `OHF-Voice/piper1-gpl` ("Fast and local neural text-to-speech engine", embeds espeak-ng, GPL-3.0, `pip install piper-tts`); Chinese voices exist in `rhasspy/piper-voices` under `zh/zh_CN/` (folders `chaowen`, `huayan`, `xiao_ya`); `zh_CN-huayan-medium.onnx` = 63,201,294 B ≈ **60 MB**. Sources: https://github.com/rhasspy/piper , https://github.com/OHF-Voice/piper1-gpl , https://huggingface.co/api/models/rhasspy/piper-voices/tree/main/zh/zh_CN , https://huggingface.co/api/models/rhasspy/piper-voices/tree/main/zh/zh_CN/huayan/medium

### C4. edge-tts
- "Python library and CLI for Microsoft Edge's online text-to-speech: neural voices, MP3 output… No Edge or API key needed"; `pip install edge-tts`; GPL-3.0. Source: https://github.com/rany2/edge-tts
- **Requires internet to Microsoft servers**: source constants `WSS_URL = "wss://speech.platform.bing.com/consumer/speech/synthesize/readaloud/edge/v1?TrustedClientToken=..."` and voice list at `speech.platform.bing.com`; also uses `SEC_MS_GEC_VERSION` ("2-143.0.3650.75") DRM token; default voice `en-US-EmmaMultilingualNeural`. Source: https://raw.githubusercontent.com/rany2/edge-tts/master/src/edge_tts/constants.py
- Chinese voices (e.g. `zh-CN-XiaoxiaoNeural`) are obtainable via `--list-voices` (Microsoft's own voice list endpoint) but the README does not enumerate them. Source: https://github.com/rany2/edge-tts

## UNCONFIRMED
- Whether `speech.platform.bing.com` (edge-tts) is blocked or degraded in mainland China — no official statement found; treat as network-dependent (UNCONFIRMED).
- A dedicated "fast path" (non-agent-run shortcut) for simple chat completions — Hermes docs explicitly describe each request as a full agent run and mention no fast path, but I cannot prove absence from official sources.
- Hermes `hermes serve` (headless backend) port/flags — "No flags or port documented" in the CLI reference (truncated page).
- Whether Hermes Skills can be invoked as standalone tools from an external API client (only agent-side `skill_view` documented; `/v1/skills` is a discovery endpoint).
- Kokoro ONNX (`kokoro-v1_0.onnx`) file size — the official repo/HF listing exposed only the `.pth` (312 MB); ONNX asset listing unavailable.

## Measured against the home instance (2026-12-13, evening)

From a Mac on the same LAN against `http://192.168.50.203:8642/v1`, 28 real
agent runs, with `scripts/probe_hermes.py`.

| Check | Result |
| --- | --- |
| `GET /health` | 200 in 78 ms, `{"status": "ok", "platform": "hermes-agent"}`, no key needed |
| `GET /v1/models` | 200, one model: `hermes-agent` |
| Auth | No key gives 401. A wrong key gives 401 |
| Question, not streamed, with the gateway's prompt (n=9) | median 9.0 s, 5.3 to 16.3 s. The slowest one called a tool. 2 of 9 past the gateway's 10 s timeout |
| Question, streamed (n=3) | first content piece at a median of 6.0 s (4.7 to 7.4 s), whole answer 6.2 to 8.9 s, 53 to 58 pieces |
| Reasoning disabled, `model_options.reasoning.enabled=false` (n=3 not streamed, n=2 streamed) | median 7.2 s; first streamed piece at 6.9 s and 7.4 s. No clear gain |
| Interpreter prompt (n=3) | median 4.1 s, 3.5 to 4.2 s, none past the gateway's 8 s timeout |
| `X-Hermes-Session-Id` | Sent twice with the same id: the second turn recalled the first. Without it: a new session, and the response header carries a new id (`api-…`). A sent id is echoed back |
| Answer shape | `choices[0].message` has `role` and `content` only, `content` is a string, `finish_reason` is `stop`. 46 to 95 Han characters, no Markdown |
| Stream events | Only `role` and `content` deltas. No `reasoning_content`, no `hermes.tool.progress` |
| The agent's own list of its tools | 25: `browser_*`, `cronjob`, `delegate_task`, `execute_code`, `memory`, `patch`, `process`, `read_file`, `search_files`, `session_search`, `skill_manage`, `skill_view`, `skills_list`, `terminal`, `todo`, `vision_analyze`, `write_file`. No `ha_*` tool, so the Home Assistant plugin is not installed |
| `GET /v1/toolsets`, `/v1/skills`, `/v1/capabilities`, `/api/model/options` | 404 on this instance, although the documentation lists them |
| Unknown model name | 200, answered normally. The name is not validated |
| Empty `messages` | 400, `Missing or invalid 'messages' field` |

edge-tts from the same home network, measured on the Mac and not on the
server: 5 of 5 Chinese sentences synthesized, 2.6 to 3.1 s each.

What this means for the two callers:

- The revival gateway's 10 s question timeout is too tight. About one question
  in five lands on the canned offline answer instead of Hermes' answer.
- Streaming buys about 1.5 s, because the answer arrives in one burst at the
  end. Time to the pen's first word is about 6 s.
- Every request without `X-Hermes-Session-Id` starts a new session. The
  gateway sends no such header, so each 问百科 question adds a session.
- The key lets its holder run `terminal` and `execute_code` on the server.

Sources: [hermesagent.com API server docs](https://hermesagent.com/docs/user-guide/features/api-server) · [CLI reference](https://hermesagent.com/docs/reference/cli-commands) · [HA plugin](https://hermesagent.com/docs/user-guide/messaging/homeassistant) · [Skills](https://hermesagent.com/docs/developer-guide/creating-skills) · [Memory](https://hermesagent.com/docs/user-guide/features/memory) · [TTS/STT](https://hermesagent.com/docs/user-guide/features/tts) · [HA REST API](https://contributors.home-assistant.io/core/internals/rest-api/) · [HA WebSocket API](https://contributors.home-assistant.io/core/internals/websocket-api/) · [conversation http.py](https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/components/conversation/http.py) · [assist_pipeline websocket_api.py](https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/components/assist_pipeline/websocket_api.py) · [intent.py](https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/helpers/intent.py) · [TTS integration](https://www.home-assistant.io/integrations/tts/) · [Fetching data](https://contributors.home-assistant.io/core/integrations/fetching-data) · [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [kokoro](https://github.com/hexgrad/kokoro) · [piper](https://github.com/rhasspy/piper) · [piper1-gpl](https://github.com/OHF-Voice/piper1-gpl) · [edge-tts](https://github.com/rany2/edge-tts)

## Measured: a fixed session header and a carried history (2026-12-13, 23:59 to 00:01)

Twelve real agent runs with the hub's child prompt as the system message, in three modes of three turns each
(the script labelled a fourth mode "neither" that sent history too, so history-only ran twice). Each mode got a
fresh session. Turn 1 plants a fact, turn 2 asks for it, turn 3 asks what the first question was. The script is
`sogou-wand/.audit/probes/session_probe.py`; its output is `session_probe.out` beside it.

| What each request carried | Turn 2 recalled the fact | Turn 3 named the first question | Turn 1 took |
| --- | --- | --- | --- |
| `X-Hermes-Session-Id` only | yes | no: it named turn 2 as the first | 22.7 s |
| `X-Hermes-Session-Id` and the history | yes | yes | 29.8 s |
| the history only, twice | yes | yes | 13.5 s, 8.9 s |

- Later turns took 4.2 to 9.2 s in every mode. Turn 1 is slow because the request asked Hermes to remember something.
- A fixed session header and a carried history together work, and answered best. The hub sends both.
- The home Hermes has a court persona of its own. One of the twelve answers called the child 陛下 and itself 臣,
  with a prompt that says not to role-play. A prompt reduces that, it does not remove it.
