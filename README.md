# pen-hub

A small service for a home server that gives a Sogou TR205 pen three things
over the house Wi-Fi: a voice assistant backed by [Hermes](https://hermesagent.com/docs/user-guide/features/api-server),
a voice memo button, and read-aloud of any text.

The pen needs the [vibe-coding-wand](https://github.com/DocWorkBox/vibe-coding-wand)
dual-boot firmware and must be in its wand (HUD) mode. pen-hub speaks the
firmware's host protocol: the pen finds the hub by UDP discovery, connects
over TCP, and sends each push-to-talk as one WAV.

**Status: test rig only. The hub is not built.** What exists is the wire
contract, the settings, the simulated pen, a fake Hermes, and the checks the
hub has to pass. `docs/brief.md` states the requirements.

## Run the checks

```sh
uv sync
uv run pytest            # contracts and the rig itself: all pass
uv run pytest tests/e2e  # the requirements: skipped until the hub exists
```

`tests/e2e` holds one test per requirement. They are skipped with the reason
`the hub is not built yet` until `pen_hub.app` imports. The first unit of work
makes them run and pass.

## Drive a hub the way the pen does

```sh
uv run python -m sim.fake_hermes --port 8642 --answer "现在是中午十二点。"
uv run python -m sim.pen_sim --discover --say "现在几点"
```

The simulated pen prints what a person at the pen would hear, and any line the
hub sent that falls outside the contract. Against a real pen, the same
protocol runs on TCP 8766 and UDP 8767.

## Layout

| Path | What it is |
| --- | --- |
| `src/pen_hub/contracts/wand.py` | The wire contract, each shape citing the pen-daemon line it came from |
| `src/pen_hub/ports.py` | What the hub needs from the outside: speech-to-text, an agent, a memo store |
| `src/pen_hub/config.py` | Settings, overridable with `PEN_HUB_<FIELD>` |
| `sim/` | A simulated pen, a fake Hermes, a fake speech-to-text. Never imported by the hub |
| `tests/contracts/` | The contract against cited upstream lines |
| `tests/sim/` | The rig proving it can pass a good host and fail a bad one |
| `tests/e2e/` | The requirements, each as a test that can pass or fail |
| `docs/brief.md` | The requirements and how to develop against them |
| `docs/research/` | What was read and measured: pen protocol, revival gateway, Hermes, Home Assistant |

## Decisions

- **Python 3.11, no runtime dependencies yet.** The upstream firmware tools,
  Hermes, and the speech and text-to-speech libraries the hub will use are
  Python. A unit that needs a library adds it.
- **The pen is the oracle.** Contract shapes were transcribed from
  vibe-coding-wand at commit `f41acac` with a line citation, so a change
  upstream can be traced to the line that moved.
- **Speech is synthesized on the pen.** The hub sends text with `tts_speak`
  and the pen's own offline voice reads it. The pen truncates at 140
  characters, so the hub splits on sentence ends.
- **The hub carries the conversation.** Hermes' `/v1/chat/completions` is
  stateless, so the hub sends the earlier turns with each question.
