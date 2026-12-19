> 本文是 2026-12-16 改版前的原 README，作为开发 / 运维参考手册保留；概览与图文介绍见 [../README.md](../README.md)。
> 2026-12-17 起推送朗读已删除（`POST /api/speak`、`GET /api/readaloud` 和后台的「推送朗读」页），下文讲到它的地方只作历史参考。

# pen-hub

A small service for a home server that gives a Sogou TR205 pen four things
over the house Wi-Fi: a voice assistant backed by [Hermes](https://hermesagent.com/docs/user-guide/features/api-server),
a voice memo button, read-aloud of any text, and the word book and the
history of what the child looked up. On the server it also serves the
owner's backend, five pages behind a passphrase.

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
has not been fetched. Every test runs from a directory of its own, so a test
that builds a hub never writes into this checkout's `data/`. The gateway's
checks, `tests/e2e/test_revival_*.py`, start it on ephemeral ports with the fake
Hermes and with edge-tts and faster-whisper swapped for `sim/fake_speech.py`.
Some of them start the real `python -m pen_hub.revival` on free ports.

On the machine that serves the hub, the model and the environment file are
already there. Point `models/sensevoice` at the model the server keeps, and
give the tests the mirror alone, not the keys:

```sh
[ -e models/sensevoice ] || ln -s ~/pen-hub/shared/models/sensevoice models/sensevoice
export HF_ENDPOINT="$(sh -c '. ~/pen-hub/shared/env; printf %s "$HF_ENDPOINT"')"
uv run pytest
```

One check loads faster-whisper, which fetches a model of its own: from 203,
76 s to give up on huggingface.co and 3 s from the mirror. With these two
lines the suite gave 1089 passed and 33 skipped there on `33c8c80`
(`docs/evidence/2026-12-16T1151-203-pytest-on-33c8c80.txt`).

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
| `POST /api/speak` | Read `{"text": "..."}` aloud on the connected pen, and keep it for the pen's 朗读 page |
| `GET /api/readaloud` | Every text pushed through `POST /api/speak`, newest first |
| `POST /api/lookups` | Add lookups to the log, in a batch. Answers `{"added": n, "known": m}` |
| `POST /api/pen/lookups` | Add the lookups the pen's own sync posts, in a batch. Answers `{"added": n, "known": m, "skipped": k}` |
| `GET /api/pen/capture/wait` | The pen's helper asking for a photo to take. Held open for up to `capture_wait_s`, then `{"id": "..."}` when a capture is waiting, or 204 when none is |
| `POST /api/pen/capture/<id>` | One NV12 frame of 640 by 480 for that capture, 460,800 bytes. Answers `{"ok": true, "chars": n}` with the characters read in it, or 410 once the capture is over |
| `POST /api/pen/read-photo` | One NV12 frame of 640 by 480, 460,800 bytes, and the text read in it, in one request: ` {"ok": true, "text": "..."}` , or `{"ok": false, "text": "", "error": "empty"}`. The 识图朗读 page of the unified system uses it; 422 for any other size |
| `POST /api/pen/transcribe` | One WAV from the pen's microphone. Answers `{"ok": true, "text": "what was heard"}` |
| `POST /api/pen/ask` | `{"text": "the question"}`. Hermes first, the fallback after, the conversation kept. Answers `{"ok": true, "text": "the answer"}` |
| `POST /api/pen/voice-ask` | One WAV: heard, then answered like `/api/pen/ask`, with `question` added |
| `POST /api/pen/translate` | `{"text": "...", "source": "zh", "target": "en"}` (codes `zh`, `en`, `ja`, `fr`): interpreted by the brain the factory translation page gets through the gateway, Hermes first and the fallback after, no tools |
| `POST /api/pen/voice-translate` | One WAV with `?source=zh&target=en`: heard, then interpreted, with `heard` added |
| `POST /api/pen/voice-memo` | One WAV: heard and filed as a memo. Honours `Idempotency-Key`. Answers `{"ok": true, "id", "text"}` |
| `GET /api/words` | The word book, newest first. Takes `q`, `limit` and `offset` |
| `GET /api/history` | Every lookup, newest first. Takes `q`, `limit` and `offset` |
| `GET /api/words/export.csv`, `GET /api/words/export.xlsx` | The word book as a file. The same two paths exist under `/api/history/` and `/api/memos/` |
| `GET /api/pen/wordbooks`, `GET /api/pen/wordbooks/<id>`, `POST /api/pen/dictation/results`, `GET /api/dictation` | 听写. The pen lists the word books and takes one whole (`<id>` is `wb-` and 12 hexadecimal characters, or 404), then posts its marks in batches; a line is named in `taken` or in `rejected`, and no batch is refused as a whole. `GET /api/dictation` lists the marks as `/api/words` does, and the same two exports exist under `/api/dictation/` and `/api/wordbooks/` |

When `PEN_HUB_API_TOKEN` is set, every `/api/*` request needs
`Authorization: Bearer <token>`. The pen's own ports cannot carry a token;
that is the wire protocol's shape, not this hub's choice. `/api/*` takes a
second credential too, the session cookie of a browser that has given the
passphrase. That is how a page of the owner's backend links to an export.
When a passphrase is set and no token is, `/api/*` needs the cookie.

A lookup record is what `POST /api/lookups` takes inside `{"lookups": [...]}`:

| Field | What it is |
| --- | --- |
| `id` | The sender's own stable id. A record whose id is already in the log is not written again. |
| `kind` | `word` or `sentence` |
| `text` | What the pen scanned |
| `detail` | The definition or the translation. It can be empty or absent. |
| `looked_up_at` | ISO 8601. A time without an offset is read as the hub's local time. |
| `source` | What carried the lookup off the pen, such as `stock-app` |

The word book lists every scanned word once, newest first. A scanned
sentence is in the history only. `q` searches the text and the detail
without regard to case. `limit` defaults to 50 and `offset` to 0, and the
answer carries `total`. An export is the whole search, not one page of it.

One record that is not a lookup refuses the whole batch with 422, and
nothing is written. The error names the record, as `lookups[3] needs a
non-empty text string`.

The pen has its own door, because it moves its sync cursor only on a 200.
`pen-scripts/sync_lookups.sh` runs on the pen once a minute. It reads the
stock app's history table and posts the new rows:

```json
{"lookups": [{"pen_id": 1, "at": "2026-12-13 22:17:11", "display": "糖猫词典笔", "result": null}]}
```

`result` is the stock app's whole lookup result as one object, or `null`
when the app stored none.
`POST /api/pen/lookups` never refuses a batch. A row that cannot become a
record is counted in `skipped` and named in the hub's log, and the other rows
go in. Only a body that is not JSON, or has no `lookups` array, is answered
422. Each row becomes one record:

| Field of the record | What it is |
| --- | --- |
| `id` | `history:<pen_id>:<at>` |
| `kind` | `sentence` when `result.type` is `sentence`. Else `word`, also when `result` is `null` |
| `text` | `display` |
| `detail` | `result.translation` when it is present and differs from `display`. Else each `<pos> <value>` of the dictionary's `usual[]`, joined by `；`. Else empty |
| `looked_up_at` | `at`, read as the hub's local time |
| `source` | `stock-app` |

The detail has no phonetics. The pen's font lacks those glyphs, and the pen
reads a word's detail aloud.

## The owner's backend

The backend is seven pages on the hub's HTTP port. A parent opens them in a
browser at home to see the child's word book, history and voice memos, to
make the pen read, and to see whether the pen and Hermes are working. The
pages ask for a passphrase, because they show the child's records and can
make the pen speak (`docs/brief.md` section 8).

### Set the passphrase

The hub never holds the passphrase. It holds a hash of it, in
`PEN_HUB_OWNER_PASSWORD_HASH`. The hash has the form
`scrypt$N$r$p$<hex salt>$<hex hash>`, so it names its own cost, and a hash
made on one machine verifies on another.

1. Run `uv run python -m pen_hub.owner_hash` in a Terminal where nobody else
   can see the screen. It asks for the passphrase twice and does not echo
   what you type. It takes no argument, so the passphrase stays out of a
   shell history and of a process list.
2. Put the line it printed into the hub's environment, in single quotes:

   ```sh
   PEN_HUB_OWNER_PASSWORD_HASH='scrypt$65536$8$1$<hex salt>$<hex hash>'
   ```

   `deploy/203/run-service.sh` reads the environment file with `sh`. Without
   the single quotes, `sh` expands each `$`, and the hub never sees the hash.

Do not type the passphrase into the Hermes chat. The chat is a record of
what it was given. Run the command in a Terminal on the home server, or on
any Mac that has this checkout.

While `PEN_HUB_OWNER_PASSWORD_HASH` is empty, the backend stays shut. Every
page, and every `/api/` request from a browser, answers with one line that
says no passphrase is configured.

### Use the pages

Open `http://<the hub>:<http_port>/` and type the passphrase. The form is the hub's
front page: `GET /login` is 404, and a wrong passphrase is answered with 401 and the
form again (2026-12-16, on the home server).

| Page | What it shows | What you can do there |
| --- | --- | --- |
| 生词本, `/words` | Every scanned word once, newest first, with its meaning, when it was last looked up and how many times | Search the word and the meaning. Download the word book as CSV or Excel |
| 词书, `/wordbooks` | The word books the parent imported: name, words, when updated | Paste a box of words, check and change every Chinese meaning on one page (GLM fills up to 50 at a click), and save. Download the list as CSV or Excel. Delete, with a second tap |
| 听写, `/dictation` | Each source's rounds and marks, the words marked wrong most, and the latest rounds | Download the marks as CSV or Excel |
| 历史记录, `/history` | Every lookup, newest first, with its time, what was scanned and what it means | Search. Download the history as CSV or Excel |
| 速记, `/memos` | Every voice memo, newest first, with its time | Download the memos as CSV or Excel |
| 推送朗读, `/readaloud` | Whether the pen is connected, and every text pushed to it | Paste a text for the pen to read. Paste a link, read its text in a preview, cut or correct it, then confirm. Read a pushed text again |
| 状态, `/status` | Whether the pen is connected and its battery, whether Hermes answers, and whether the revival gateway answers on this machine | Check again |

A page shows 50 rows, and the link under the table leads to the next 50. An
export holds the whole list, or the whole search.

A login sets the cookie `pen_hub_owner`. It carries 32 random bytes, and it
is `HttpOnly` and `SameSite=Strict`. The hub keeps sessions in memory, so a
session ends when the hub stops, after twelve hours without a request, or at
**退出**. A wrong passphrase runs the same scrypt as a right one and gets the
login page again. Ten wrong passphrases within a minute from one address
shut that address out for a minute.

The text of a link keeps what the page shows, in its order. The menus around
an article come with the article, so cut them in the preview before you
confirm. A preview holds the first 2000 characters of a page.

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
| `hermes_session_id` | `pen-hub:main` | Sent as `X-Hermes-Session-Id` on every chat request, so that Hermes holds one conversation for the hub. Empty sends no header |
| `fallback_base_url` | (empty) | Base URL of an Anthropic-Messages endpoint used when Hermes fails, returns nothing, or stalls past `fallback_after_s`. Requests go to `{fallback_base_url}/v1/messages`. Both `fallback_base_url` and `fallback_api_key` must be set to enable the fallback |
| `fallback_api_key` | (empty) | Value sent in `x-api-key` to the fallback endpoint. While empty, only Hermes is asked |
| `fallback_model` | `glm-4.5-air` | Model name sent to the fallback endpoint |
| `fallback_after_s` | `12.0` | Seconds to wait on Hermes before failing over to the fallback when fallback is enabled. Capped at `turn_budget_s` for chat and 问百科, and at `translate_timeout_s` for 对话翻译 |
| `turn_budget_s` | `28.0` | The one number that bounds a turn, from the question reaching the hub to the answer or the failure sentence leaving it. 28 keeps a turn under the 30 seconds a child waits (brief R3). The revival gateway's 问百科 waits the same number for Hermes |
| `answer_prompt` | (the text in `config.py`) | The first message of every Hermes request: who is holding the pen, how short to answer (`{max_chars}` is replaced with `answer_max_chars`), and that the model never controls a device in the home |
| `answer_max_chars` | `200` | The most an answer may run to, after Markdown and emoji are removed. A longer answer is cut after a sentence ender, and the same number fills `{max_chars}` in `answer_prompt` |
| `code_input_route` | `memo` | What a VOL+ push-to-talk does: `memo` or `agent` |
| `memos_path` | `data/memos.jsonl` | Where memos are appended |
| `lookups_path` | `data/lookups.jsonl` | Where lookups are appended |
| `readaloud_path` | `data/readaloud.jsonl` | Where pushed read-alouds are appended |
| `wordbooks_path` | `data/wordbooks.jsonl` | Where the word books imported in the backend are written, one line a change; the latest line for a book wins |
| `dictation_path` | `data/dictation.jsonl` | Where the marks of every round of 听写 are appended as the pen sent them |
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
| `owner_password_hash` | (empty) | The hash of the owner's passphrase, as `python -m pen_hub.owner_hash` prints it. While it is empty, the owner's backend stays shut |
| `gateway_test_url` | `http://127.0.0.1/tr/wifi/test.do` | The revival gateway's test address. The 状态 page reads 运行中 when it answers 204, and 未运行 when nothing answers |
| `asr_num_threads` | `2` | ONNX threads per decode; a hub decodes one clip at a time |
| `asr_language` | `auto` | SenseVoice language hint; `zh` forces Chinese |
| `capture_wait_s` | `30` | How long the helper's request for a photo to take is held open before it is answered that none is wanted |
| `capture_timeout_s` | `12` | How long the hub waits for the photo once the screen asked, before the pen says 没有拍清楚，请再拍一次 |
| `capture_max_chars` | `140` | The most of what the camera read that the pen says aloud. 140 is where the pen cuts speech by itself |

## One system on the pen: the castle inside the stock app

`pen-unified/` does away with the mode switch. The factory app `/oem/bin/dicpen`
is started with `libqthook.so` preloaded. The hook answers the app's one
`QQmlApplicationEngine::load(QUrl)` with `CastleRoot.qml`, which is the stock
`main.qml` with its imports by absolute `qrc:` URL and the castle as the first
page of the stock page stack. Nothing of the factory app changes on disk, and
without the two environment variables the app runs as it always did.

The hook also serves `127.0.0.1:18791` for our pages: `POST /<verb>` runs
`pen_cmd.sh <verb>` off the Qt thread and answers its output as JSON. A request
body (a question, or a WAV from the pen's microphone) is written to a file first,
so no child's words pass through a shell.

**The home is a gilded object on four pages** (the owner's choice, 2026-12-15; its cards were
laid out again by the owner's word of 2026-12-17, “首页 3 个，查词典、AI 聊天、录音。其他页面都是
4 个卡片，归归类排”, and 朗读 was dropped the same day). The castle of
brick and windows gave way to antique gold on midnight blue: a double rule with a scroll at each
corner, cards of dark glass in a double rule, a beaded medallion with the function's sigil in gold,
and the name baked in gold, and nothing else on a card. There are four pages, so that no name
comes near a rule: three tall cards on each of the first two, 常用 (查词典, AI 聊天, 录音) and 说与听
(对话翻译, 语音速记, 识图朗读), and four wide cards on each of the others, 记录与设置 (生词本, 听写,
历史记录, 设置) and 音乐 (the four plays). A drag along the cards
turns the page, and so does a diamond of the pager at the foot; the name of the page stands at the
left of the header. Every picture is drawn by `scripts/build_home_art.py` into `pen-ui/assets/home/`
(`--check` says whether the PNGs are what it draws); `tools/ui_preview/render_pen.sh` draws a page
with the pen's own Qt from its RAM. When the home first stands it plays the opening of Hedwig's
Theme once (`pen-ui/assets/boot-chime.mp3`, made by `scripts/make_boot_chime.py`), and anything
opened from the home silences it; at volume zero nothing is heard.

**The keys come first** (the owner's word, 2026-12-15). The pen has the tip switch
(`KEY_CAMERA`), 音量+ and 音量− (`KEY_VOLUMEUP`, `KEY_VOLUMEDOWN`) and 电源, read by the
factory app's `DevManager`, which turns the two volume keys into signals (`volUp`,
`volDown`, `longVolUpPressed`, `longVolUpReleased`, `longVolDownPressed`,
`longVolDownReleased`; its symbols in the factory binary). Measured on the pen on
2026-12-15 with presses written to the key device: a press is a long one after 0.48 s,
`volDown` and `volUp` are announced when a short press ends and never for a long one,
and the volume steps down or up at that same moment. `pen-unified/VolumeKeys.qml` binds
them for each of our pages: a volume key held down talks (press, speak, release), a tap
steps to the next or the previous thing, and the volume the factory app stepped is put
back at once; the factory volume slider stays away while one of our pages is shown.
With the castle the wrapper no longer runs the upstream return-gesture watcher, which
read a volume key held three seconds (or four taps) as "back to the old launcher": the
pen tip still opens 查词典 on the castle, as the factory home page does. The six pages
changed that day are brought to the rule for a child's screen (`AGENTS.md`, Product rules): words
of 14 px or more and targets of 44 px or more, the back key's target 56 by 44 with its pill as
the picture; `tests/test_unified.py` holds them to it. Not measured yet: a back key. The pen's key device also names `KEY_ESC`, `KEY_NEXT` and
`KEY_PREVIOUS`, but a press of each written to it was neither logged by the factory
app nor delivered to a page, so which key is "back", and whether there is one, is open.

| Page | A volume key held down | A tap on 音量− / 音量+ |
| --- | --- | --- |
| AI 聊天 | talk; releasing asks | the next / the previous ready question, asked at once |
| 对话翻译 | 音量减: speak Chinese and hear the other language; 音量加: speak the other language and hear Chinese | moves the other language on: 英语, 日语, 法语 |
| 语音速记 | talk; releasing files it | nothing |
| 录音笔 | starts or stops the recording | starts or stops the recording |
| 识图朗读 | takes the photo | takes the photo |
| 朗读 | reads the next / the previous text | the next / the previous text |

**On the pen since 2026-12-15, 17:52 to 17:59** (measured in the real app first, `docs/verification.md`,
"The three units in the real app"): four narrow batches beside the other sessions' ones, since a whole
`unified-1` from this branch would put their pages back: `hook-1` (the hook's sockets close on exec, so
no helper keeps its port when the app is restarted), `keys-1` (the key component, the six pages to the
rule and the capture helper), `translate-1` (our 对话翻译 page, its helpers and the home that opens
the tile) and `ask-1` (the ask helper tries a passing refusal from GLM once more), each with `tools/pen_batch.sh check`, its backup under `pen-hub-bak/` and `rollback`; and the
wrapper without the upstream `--watch-return` watcher (a volume key held three seconds meant "back to
the old launcher", and a long question holds one; the backups are in `pen-hub-bak/wrapper-1/`).
`tools/pen_restart.sh` restarts the app through its wrapper: one started by hand stops on a page
push and leaves the screen unable to wake (`AGENTS.md`).

| Tile | What happens |
| --- | --- |
| 查词典, 生词本, 历史记录, 设置 | `PenSettings.pageStack.pushPage(...)`: the stock page opens on the same stack, and its back button returns to the castle. No second process |
| 对话翻译 | `TranslatePage.qml`, our own page (the factory one asks the home gateway, so away from home it only says there is no network). Hold 音量减 and speak Chinese, or 音量加 and speak the other language (英语, 日语, 法语; a tap on a key moves it on); the pen shows and says it in the other language. At home `translate_once.sh` sends the WAV to `POST /api/pen/voice-translate`; away from home the plan's recogniser hears Chinese and English, GLM interprets with the gateway's interpreter prompt (measured from the Mac on 2026-12-15: six pairs in 0.8 to 1.1 s), and the plan's voice says it in the other language. Japanese or French speech is heard at home only |
| 识图朗读 | `CapturePage.qml`. Press a volume key (or the button): `capture_once.sh` turns the lamp on, lets the camera's exposure settle (the first eleven frames of a stream are dark; it keeps the twenty-first) and keeps the shot in `/tmp/vibewand-capture-once/last.jpg`, which the page shows. At home the frame goes to `POST /api/pen/read-photo` (Vision on the server). Away from home, with `cloud.env` on the pen, the same shot goes to GLM's vision model. What went wrong is said and shown by its cause: `camera_failed` (no frame), `too_dark` (the lamp lights nothing), `empty` (no text in the shot: 没看到字，笔尖贴住字再拍一次), `hub_down`, `offline` |
| AI 聊天 | `ChatPage.qml`. Hold the button and talk: `arecord` on the pen, the WAV to `POST /api/pen/voice-ask` at home. Away from home the WAV is heard by the Ark Agent Plan's recogniser (`arkasr.so`) and the words go to `ask_once.sh`: GLM with a `web_search` tool on Tencent WSA SearchPro, used only when the model asks. Four ready questions work on any network |
| 语音速记 | `MemoPage.qml`. Hold and talk. The pen saves an MP3 in the recorder library. 传到手机 opens the same LAN download page. The home hub transcribes through `POST /api/pen/voice-memo` and queued memos are retried when the page opens. |
| 朗读 | `ReadaloudPage.qml`. The texts pushed on the owner's 推送朗读 page, newest first; a tap reads one whole on the pen. Needs the home hub |
| 录音 (the first card of the home's second page) | `RecorderPage.qml`. Tap once to start, talk, tap again to stop. An MP3 on the pen, with the page's address for a phone under 传到手机. See the recorder section below |
| 音色 (a cell of the factory 设置 page, above 声音) | `VoicesPage.qml`, opened from the cell that `SettingsVoiceRow.qml` puts into the factory's grid when that page is shown. The ten voices of `voices.json` (the plan's 2.0 model), four on a page and three pages like the home's: a drag turns the page and the pager at the foot says how many there are. A tap makes a voice the pen's and plays a sample of it, by the plan's voice alone (asked once more when a connection stalls), and the last one tapped is the one every Chinese answer, reading and translation is spoken in. A tap on a volume key steps through them |

What the pen says comes through `speak_once.sh`. For Chinese it asks the plan
for the voice saved in `/userdata/vibewand/voice.json` (`voices_once.sh
voices-pick` writes it; nothing chosen is the default of `voices.json`, 高冷女声 until the owner picks). With `ARK_PLAN_API_KEY` in
`cloud.env` the text goes in one request to the plan's voice
(`doubao-seed-tts-2.0`, bare PCM over HTTPS) and is played as it arrives:
measured on the pen on 2026-12-15, a 65-character text starts at 1.5 s and a
182-character one at 1.3 s, and 13.4 s of sound takes 14.6 s. Without the plan
(cannot be reached, or it says no) the pen's own offline voice says it, sentence
by sentence, cut by `sqlite3` because the pen's sed, cut and awk count bytes and
cut Chinese text inside a character: 65 characters take 16 s. `stop_speech.sh`
silences the pen (`POST /stop-tts`): the player, the offline voice, the script
that feeds them and a request still on its way.

Keys stay off the repository: `pen-unified/push_cloud_env.sh` writes
`/userdata/vibewand/cloud.env` (mode 600) from `.audit/203/glm-direct.env`,
`.audit/203/wsa-search.env` and `.audit/203/ark-plan.env`. The plan carries
speech only; its text models may not be called through an API, so the brain
away from home stays GLM (whose key went over its weekly allowance on
2026-12-15 until 10:50), and at home the hub's own recogniser hears the pen
first.

The hub's side for these pages: `POST /api/pen/read-photo` (one NV12 frame, the
text read in it), `POST /api/pen/transcribe` (one WAV, the text heard),
`POST /api/pen/ask` (`{"text": "the question"}`, answered by Hermes first and
the fallback after, with the conversation kept), `POST /api/pen/voice-ask` (a WAV, heard then answered) and `POST /api/pen/voice-memo` (a WAV, filed).
The translation page's two are `POST /api/pen/translate` (`{"text", "source", "target"}`)
and `POST /api/pen/voice-translate` (a WAV with `?source=&target=`), both answered by
the interpreter the factory page gets through the gateway.

- Build the hook on a Mac: `pen-unified/build.sh`, and the ear with
  `pen-unified/build_arkasr.sh` (Apple clang with `--target=aarch64-linux-gnu`
  and no headers, linked by rust-lld). The committed `libqthook.so` and
  `arkasr.so` are those builds, and a test rebuilds each and compares.
- Put it on the pen: `tools/pen_batch.sh check unified-1`, then `apply`. The
  batch also replaces the wrapper, which then boots into the stock app with the
  hook, and falls back to the wand launcher whenever
  `/userdata/vibewand/unified/libqthook.so` or `CastleRoot.qml` is missing.
  The hardware gestures still open the wand launcher.
- Take it off: `tools/pen_batch.sh rollback unified-1`.

Measured on the real pen on 2026-12-14, from RAM and then from flash: `docs/verification.md`.

## The recorder: the recordings off the pen

录音 is the first card of the home's second page (a drag or the pager turns
the page) and opens `RecorderPage.qml`. Tap once to start, talk, tap again to stop. The sound is an MP3 on the pen (16 kHz mono,
32 kbps, about 4 KB a second) in `/mnt/sdcard/vibewand/recordings/` (the pen's
2.9 GB partition; moved there from the 504 MB `/userdata` on 2026-12-17, the old
path left as a link), one line per
recording in its `index.tsv`. Leaving the page does not end a recording.
Nothing else is on the pen for it yet: no transcript, no summary.

Two roads bring the recordings back. Both serve the same page
(`src/pen_hub/share/index.html`) and answer the same API
(`docs/research/recorder.md`, section 4):

- **Over the cable.** The USB port of this pen carries adb only, and one
  transfer over about 50 KB wedges its adbd. `uv run python -m
  pen_hub.recorder_usb` serves `http://127.0.0.1:8792/` on the computer and
  reads each file in blocks of 32 KB, one `dd` and one pull a block: 614 to
  632 KB/s, measured on 2026-12-14. `--serial`, `--adb` and `--port` choose the
  pen, the adb binary and the port.
- **Over the pen's Wi-Fi.** Under 传到手机 the pen shows a QR code and an address such as
  `192.168.179.137/482913/`. A phone on the same Wi-Fi, its own hotspot or the
  home network, opens it in its browser and plays, downloads or deletes.
  Behind it is `sharehttpd`, a static aarch64 program of 16 KB that binds the
  pen's address, serves only under its eight-digit token, and stops by itself
  after fifteen quiet minutes.
- **Through a hotspot of the pen's own.** Where no Wi‑Fi is shared with the
  pen, 传到手机 asks `hotspot_once.sh` (`ap-on`) to make the pen a hotspot:
  it leaves the Wi‑Fi it is on, becomes a WPA2 network named after its address
  (`TR205-6031`) with a password kept in `/userdata/vibewand/hotspot.key`,
  hands out addresses from `10.201.126.1`, and the same share server serves
  on that address. The page shows the name, the password and the address.
  `ap-off` (the 关闭热点 button, or fifteen quiet minutes) starts again what
  had the pen on Wi‑Fi, as it ran. Everything but the key is in RAM, and a
  start that fails leaves the pen as it was. hostapd and dnsmasq were shipped
  on the pen; its driver runs AP mode, and a Mac on the hotspot opened the
  page and took a recording (2026-12-16, `docs/research/hotspot.md`, §4).

The pen has one microphone: while it records, AI 聊天 and 语音速记 cannot
hear, and they no longer end a recording.

Both go on the pen with the castle. `tools/pen_batch.sh check unified-1`
records three seconds from RAM and asks the server from RAM before anything
reaches flash, then `apply` writes it. Bluetooth was weighed and left out: the
pen's controller is BR/EDR only on a 1.5 Mbaud UART, and an iPhone cannot use
it for files (`docs/research/recorder.md`, section 6).

The trunk's `unified-1` has carried these files since `b0dbf43` (2026-12-15).
`recorder-2` is for a pen that still holds another session's older `unified-1`:
the five files that are the recorder's own and nothing else
(`tools/pen_batch.sh check recorder-2`, then `apply`).

`hotspot-1` is the hotspot alone: the helper, the dispatcher and the recorder
page. Its pre-flight runs in the pen's RAM and never opens the hotspot.

## The music plays: the engine and the music room

Four plays of the FoloToy “AI Passport” community, re-implemented for the pen
with original names and art: a tuner, a city radio, a voice changer and the
OCTAVE music toolbox. `docs/research/plays/` holds a design for each, the
station directory, and `contract.md`, which fixes what they share. The castle
home has two pages: the first holds the castle's nine tiles, the second five
cards, the recorder first and then the four plays, each opened as a page on
the same stack. A drag along the tiles turns the page, and so does the pager
at the top (back, two dots, forward). Nothing on the home is smaller than a
tile of the first page (`AGENTS.md`, Product rules); a picture of either page
comes from the pen's own Qt with `tools/pen_home_shot.sh`, and on a pen that
carries other sessions' files the home travels alone as batch `home-1`.

`pen-unified/pentools/` is their engine: one program, built for the pen like
the hook is (Apple clang with no target headers, rust-lld, `-Oz`, stripped, 43.5
KB) and carrying its own arithmetic, system calls and entry point, so it needs
nothing that is on the pen only by chance. It is a set of Unix filters that the
shell helpers wire into pipelines:

| Command | What it does |
| --- | --- |
| `pitch` | The pitch of the microphone (YIN, refined by the phase the first harmonic advances: within three cents from E2 to E6), 50 frames a second, into a state file the page polls |
| `analyz hold` | A held note: how far from its note, how much it wobbles, how far it drifts, its vibrato, a score out of 100 once it has lasted two seconds |
| `analyz range` | The lowest and highest note sung, with the voice type |
| `scope` | Level in dB, 32 bands, chroma and the key it suggests, the centroid, onsets, eight seconds of history: what the scope page draws |
| `synth tone`, `chord`, `scale`, `seq` | Sound: every timbre a table of harmonics (sine, organ, string, piano, pluck, guitar, tanpura, wood), in tune and as loud as each other; `seq` takes its events as JSON |
| `synth metro`, `synth drone` | The metronome with the seven time signatures, and a drone; both follow a control file, are paced to the speaker and fade out on stop or SIGTERM |
| `fx`, `level`, `info` | The voice changer's thirteen voices, and two readings of a recording while it is being made |
| `ts` | A transport stream in, bare AAC frames out: the pen's GStreamer 1.14 cannot demux the clock-less streams of the national and the Beijing stations; what is not a transport stream passes through |

On this Mac nothing of the engine runs for the pen's processor, so
`tests/test_pentools.py` builds the same sources as a program of the Mac and
feeds it tones, a voice, silence, noise and a transport stream (86 checks).
The batch's pre-flight (`tools/pen_batch.sh check music-1`) runs the engine and
every play's helper on the pen from its RAM before a byte reaches flash.

Measured on the Mac, 2026-12-15: a steady tone scores 100, a tone with a 5, 6.5
or 7 Hz vibrato 99 with the vibrato reported and not counted, a slide of 30
cents over four seconds 49.

On the pen (2026-12-15, from RAM): the engine starts, hears its own A2, changes
a voice, and the pen's player and microphone take its bytes; the tuner's meter
writes frames 0.36 s after its start; the voice changer records the speaker
while it sounds; OCTAVE's metronome beats and its settings stay; the radio plays
中国之声 in 1.9 s and 动感101 in 2.0 s. The pen's microphone is one device: a
second recorder is refused until the first is gone. The batch is on the pen's
flash since 2026-12-15 07:50: through the hook every verb answers and
`GET /state` reads in under 3 ms at the 95th percentile at 12 Hz. The seventeen
pages were rendered off screen by the pen's own Qt 5.9.4
(`docs/evidence/2026-12-15T0810-music-*.png`); hands first used them on
2026-12-15 at about 10:51 (the pen's log, read by another session), and what the
hands thought is not on record. `docs/verification.md` ("The music plays") holds
the numbers.

The plays are in the trunk's `unified-1` since 2026-12-15. `music-1` is for a pen
that still holds another session's older `unified-1`: the files that are the
music room's own, and the three where it added its entry (`tools/pen_batch.sh
check music-1`, then `apply`); its rollback puts those three back and takes the
music room away.

## The pen's function list

The home screen is a QML file on the pen (`docs/research/wand-protocol.md`,
section 11). It reaches the hub through one action, `switch_conversation
{id, title}`, which the pen daemon forwards verbatim. The hub answers with
the `state` that puts a page on the screen, or with the speech that reads
one entry.

| Id the pen sends | What the hub does |
| --- | --- |
| `launcher:read`, `launcher:words:<page>`, `launcher:history:<page>` | Sends one `state`. `conversation_title` is 朗读, 生词本 or 历史记录. `focus` is one line of guidance. `conversations` holds the page's four rows. `last_text` reads `第 a/b 页`, or `还没有记录` when the list is empty. |
| `read:<id>`, `word:<id>`, `history:<id>` | Reads that entry on the pen, after a `state` that says 正在朗读. A word is read for its meaning, or as the word when it has none. While a push-to-talk turn is in flight, the pen gets the busy sentence instead. |
| `launcher:capture` | 识图朗读. Sends a `state` that says 正在看，请拿稳 and queues a photo for the pen's helper. When the photo comes and has a line in it, the pen reads the line and a `state` shows it under 我读到的是. Otherwise the pen says 没有拍清楚，请再拍一次 and the `state` says 没有看清，再拍一次. Asked for while a turn is in flight, the pen gets the busy sentence instead. |

A list named without a page is its first page. A page past the last one
shows the last one. Any other id is ignored. A row of `conversations` is
`{"id", "title", "sub"}`. `title` is at most 16 characters and `sub` at most
28, because the screen is 320×170. Send the row's `id` back to have it read.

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
`hermes_api_key` and `hermes_model`. When `fallback_base_url` and
`fallback_api_key` are both set, both 问百科 and 对话翻译 fail over to that
Anthropic-Messages endpoint when Hermes fails or stalls past `fallback_after_s`.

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
| `src/pen_hub/fallback.py` | Anthropic-Messages fallback adapter (`AnthropicAgent`), Hermes-first wrapper (`FallbackAgent`), and `build_agent` |
| `src/pen_hub/records.py` | The lookup log on one JSONL file, and the word book and the history read from it |
| `src/pen_hub/exports.py` | The word book, the history and the memos as CSV and as Excel |
| `src/pen_hub/owner.py` | The owner's lock, which is the hash of the passphrase, the sessions a login opens, and the bound on guessing |
| `src/pen_hub/owner_hash.py` | `python -m pen_hub.owner_hash`, which prints the hash of a passphrase you type |
| `src/pen_hub/pages.py` | The owner's backend as HTML pages, drawn with the standard library only |
| `src/pen_hub/webtext.py` | A web page as the text a person reads, for the link an owner pushes |
| `src/pen_hub/readaloud.py` | The pushed read-alouds on one JSONL file |
| `src/pen_hub/launcher.py` | What the hub answers when the function list asks for a page, or for one entry to be read |
| `src/pen_hub/camera.py` | The frame the pen's camera takes, NV12 640 by 480, and how to get its pixels |
| `src/pen_hub/vision.py` | The photo-to-text port on macOS Vision |
| `src/pen_hub/capture.py` | The photo the screen asked for: waited for, brought in through the door, and read out |
| `src/pen_hub/__main__.py` | `python -m pen_hub` |
| `src/pen_hub/revival.py` | `python -m pen_hub.revival`. Imports the vendored gateway and rebinds in it what must change |
| `vendor/sogou-revival/` | Upstream's gateway, byte for byte. `UPSTREAM.md` holds the hashes. Never edited |
| `scripts/fetch_sensevoice.py` | Downloads the model, verifying size and sha256 |
| `sim/` | A simulated pen, a fake Hermes, a fake Anthropic endpoint, a fake speech-to-text, a fake edge-tts and faster-whisper. Never imported by the hub |
| `tests/fixtures/asr/` | Three WAVs written by the pen's writer tooling, junk chunks included |
| `tests/fixtures/camera/` | One frame of the pen's camera with a line of Chinese and English in it, zlib-compressed |
| `tests/contracts/` | The contract against cited upstream lines |
| `tests/sim/` | The rig proving it can pass a good host and fail a bad one |
| `tests/e2e/` | The requirements, each as a test that can pass or fail |
| `pen-unified/` | The single system: `qt_load_hook.c` and its build, `arkasr.c` (the plan's ear, a WebSocket recogniser client built the same way), the castle root, our four pages (`CapturePage`, `ChatPage`, `MemoPage`, `ReadaloudPage`), and the helpers the hook runs: `pen_cmd.sh`, `capture_once.sh`, `ask_once.sh`, `voice_once.sh`, `speak_once.sh`, `readaloud_once.sh` |
| `docs/brief.md` | The requirements and how to develop against them |
| `docs/research/` | What was read and measured: pen protocol, revival gateway, Hermes, Home Assistant |

## Decisions

- **Python 3.11.** The upstream firmware tools, Hermes, and the speech and
  text-to-speech libraries the hub will use are Python. A unit that needs a
  library adds it; so far that is sherpa-onnx and numpy for the recogniser,
  and openpyxl for the Excel export.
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
- **The text in a photo is read on the hub, by macOS Vision.** Hermes reads
  no images, and the home server is a Mac, so the hub uses the system's own
  recogniser in Chinese and English: offline, and about a quarter of a second
  for one frame. The pen's link carries recordings but no picture, so
  `pen-scripts/capture_helper.sh` takes the photo on the pen and posts it to
  the HTTP door: it asks for work in a long poll, lights the lamp, takes four
  frames from the camera's second output and posts the last. How the camera
  sits against the paper is not known, so a frame is read as it came and
  turned by 90, 180 and 270 degrees, and the turn with the most confident
  characters is kept. The level is accurate, because the fast one does not
  read Chinese.
- **The hub carries the conversation.** Hermes' `/v1/chat/completions` is
  stateless, so the hub opens each request with `answer_prompt` and sends
  the earlier turns with each question.
