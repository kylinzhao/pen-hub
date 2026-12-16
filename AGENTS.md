# pen-hub

Software for a Sogou TR205 dictionary pen that belongs to a child in grade 4,
and for the home server it talks to. Read `docs/brief.md` first. It holds the
requirements, the decisions the owner already made, the done-checks and the
constraints. The facts behind it are in `docs/research/`. `README.md` explains
how to run the hub.

## Verify before claiming done

```sh
uv run pytest            # contracts, the rig, the hub, the requirements
uv run ruff check . && uv run ruff format --check .
```

A requirement in `docs/brief.md` section 3 is done only when it holds on the
real pen or on the real server, and its evidence is in `docs/verification.md`
with a time: a screenshot, a video time point, or real command output.

## Rules of this repository

- `sim/` and `tests/e2e/` state the requirements. Do not edit them to make a
  test pass. If a check is wrong, say why and get the operator's agreement first.
- `src/pen_hub/contracts/wand.py` is transcribed from the pen firmware with a
  line citation per shape. Change it only with the upstream line that moved.
- More than one session may work in this tree. Check `git status` and `git log`
  before editing, and ask about changes you did not make. Only one session
  drives the pen or the server at a time.
  Before a batch goes to the pen, look at what is on it: the files in
  `/userdata/vibewand/unified/` and the newest directory under
  `/userdata/vibewand/pen-hub-bak/` tell whether another session wrote there,
  and a branch that does not hold the trunk's version of `unified-1` would take
  the other session's files off the pen (it happened on 2026-12-15, 06:00 to 06:44).
  Before the stock app is restarted, look at who runs it: `/userdata/system/dicpen`
  in state `T` and an app that is not its child mean another session is testing
  by hand; leave both alone (2026-12-15, 12:34: an app another session had started
  was killed, and the screen stayed off until the wrapper was resumed).
  A dark screen with adb alive is read before anything is restarted:
  `/sys/class/backlight/backlight/bl_power` (0 is on) says what the stock app
  did, `/sys/class/drm/card0-DPI-1/dpms` and `enabled` say what weston did with
  the panel, and `/sys/kernel/debug/dri/0/summary` (`VOP ... ACTIVE`) whether
  it is drawing. On 2026-12-15 the panel was off from 12:41 on (weston's output
  disabled, a DRM commit warning in the kernel log) while the app, restarted by
  three sessions, kept logging `SCREEN_ON` on a backlight alone: the owner found
  the pen dead at 14:12 and again at 14:32. `kill $(pidof weston)` brings weston
  back through `/oem/bin/sg_weston.sh` (14:37:31, the panel on again), and the
  stock app has to be restarted after it, because the old one goes on drawing
  to the display service that is gone (17:02). A script that stops the wrapper
  and runs the app by hand (the keys' session did so ten times that afternoon)
  or that opens a window on the pen's real screen ends with the wrapper resumed
  and these three files read.
- The key for Hermes lives in a file and is read into an environment variable.
  It never goes into the repository, a memory, or a chat message.

## The pen

The pen is a child's device and the only one there is.

- **Every write to the pen needs the operator's confirmation, one per batch.**
  Before the batch, name the files, the backup and the one-command rollback.
  A write is confirmed only when the operator says so in the current session.
- Never touch partitions, boot or `oem`. The files this project changes are
  `/userdata/system/dicpen` (the boot script), `/userdata/vibewand/Main.qml`
  and its `Main.qmlc` cache (the screen), `/userdata/vibewand/config.json`,
  and, for the revival gateway, `/etc/hosts` and the CA bundle.
- USB adb wedges on transfers over about 50 KB. Small commands go over adb,
  bytes go over Wi‑Fi tftp. The measured details are in the project memory.
- The hub synthesizes speech on the pen (`tts_speak`, 140 characters a piece).
  Do not add a server-side TTS for wand mode.

## Server and deployment

The home server is a Mac at 192.168.50.203 with no Docker. There is no SSH to
it. **It is operated through Hermes**: ask Hermes, over its API, to run a
script on that machine and return its output verbatim. It works; one read-only
batch took 14 s on 2026-12-13.

- Write each batch of work as one idempotent script. One request to put it on
  the server and run it. Not one request per command.
- Leave the services already there alone: ports 2222, 8088, 1643, 2283, 6379,
  8642, 8787, 8788, 8791, 8799, 9119, 9120, 9200, and (listening on 2026-12-16,
  when 2222, 1643, 6379 and 9200 were not) 1025, 1081, 4709, 9223 and 17890,
  and Hermes' own config, key and panel.
- Keep everything under one directory, and prefix launchd labels with
  `com.zhaoliang.pen-hub`. `uv`, `git`, `ffmpeg`, `openssl` and Python 3.11
  are already installed. Install nothing system-wide.
- Ports for this project: 8790 for the hub's HTTP, 8766 and 8767 for the pen,
  and 80, 443, 8780, 8783 for the revival gateway. On that machine Hermes
  answers at `http://127.0.0.1:8642/v1`, model `hermes-agent`.
- `scripts/probe_hermes.py` re-measures Hermes. It took about 6 s to its first
  streamed word, 9 s to a whole answer, 4 s for a translation.

## Product rules

- The pen is a dictionary pen first. Scan, lookup and automatic pronunciation
  come before anything added here.
- The home screen is a function list of our own, in an original magic-school
  style. Draw the art: do not copy protected characters or logos. Show the
  owner two or three prototype screenshots and wait for a pick before building.
- **A child in grade 4 uses the pen with a finger, on a 320×170 screen.** Every
  word and every thing that can be tapped is as large as the screen allows.
  A new function enters the home as a regular tile in the grid, the size of
  the others (the smallest is 95×44): never as a small pill, a badge in a
  corner or a strip laid over another tile, and nothing on the home is shrunk
  to make room. Where the grid is full, the home gets a page. The words that
  name a function or an action are 16 pixels or more on the home and 14 or
  more on a page, and nothing a child must read is under 12. A thing that can
  be tapped is at least 44 pixels high and as wide as its words. Pages built
  before this rule have smaller words and buttons: bring them up to it when a
  page is next changed. The owner rejected the recorder's 34×15 pill on
  2026-12-15 (“点也点不到”). Nobody here has a finger: state the hit boxes in
  a test, look at a picture from the pen's own Qt, and call a layout verified
  only after a person has tapped it.
- An AI reply is for a child in grade 4: two or three sentences, at most 80
  characters by default and configurable, spoken in a female voice.
- The owner's backend asks for a password on the LAN. It shows the child's
  records and can make the pen speak.

## pstack in ZCode

pstack is written for Cursor. This is the mapping for ZCode, in place of the
`~/.claude/rules/pstack-models.md` that `setup-pstack` would write.

| pstack says | In ZCode |
| --- | --- |
| `subagent_type: "poteto-agent"` | `poteto-agent`, also registered as `pstack:poteto-agent`. The kickoff still starts with `Read <pstack>/skills/poteto-mode/worker.md before anything else.` |
| `subagent_type: "comment-sicko"` | `comment-sicko`, also `pstack:comment-sicko`. It is read-only by its own description |
| `readonly: true` / `false` | `Explore` / `poteto-agent` |
| `Task`, `AskQuestion` | `Agent`, `AskUserQuestion` |
| Run another pstack skill | `Skill` with `pstack:<name>` |
| `environment: "cloud"` | A git worktree on a new branch |
| Any role model, panel seat, or slug | `inherit-parent`: omit `model`. One vendor is available, so skip the cross-judge and say so |
| `/deslop`, `control-ui`, `control-cli`, Bugbot, Cursor Automations | Not available. Write `Skipped in ZCode: <step>. <reason>.` and continue |

`<pstack>` is `~/.zcode/cli/plugins/cache/cursor-plugins/pstack/0.15.51`.
Skills resolve by name (`pstack:poteto-mode`, `pstack:architect`), so read
them from there rather than fetching.
