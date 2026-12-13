# pen-hub

A home-server companion for the Sogou TR205 pen. Read `README.md` first,
then `docs/brief.md` for the requirements and `docs/research/` for the
facts behind them.

## Verify before claiming done

```sh
uv run pytest            # contracts and the rig must pass; tests/e2e are the requirements
uv run ruff check . && uv run ruff format --check .
```

A requirement is done only when its test in `tests/e2e/` passes without being
skipped. Against the real pen, record the command output or the timestamped
observation in `docs/verification.md`.

## Rules of this repository

- `sim/` and `tests/e2e/` state the requirements. Do not edit them to make a
  test pass. If a check is wrong, say why and get the operator's agreement first.
- `src/pen_hub/contracts/wand.py` is transcribed from the pen firmware with a
  line citation per shape. Change it only with the upstream line that moved.
- Flashing the pen, or editing its `/etc/hosts` or CA bundle, waits for the
  operator's explicit confirmation. So does any write to the
  `vibe-coding-wand` checkout next to this project.
- The hub synthesizes speech on the pen (`tts_speak`, 140 characters a
  piece). Do not add a server-side TTS for wand mode.

## pstack in ZCode

pstack is written for Cursor. This is the mapping for ZCode, in place of the
`~/.claude/rules/pstack-models.md` that `setup-pstack` would write.

| pstack says | In ZCode |
| --- | --- |
| `subagent_type: "poteto-agent"` | `general-purpose`. The kickoff still starts with `Read <pstack>/skills/poteto-mode/worker.md before anything else.` |
| `subagent_type: "comment-sicko"` | `Explore`, and the brief says "do not edit files" |
| `readonly: true` / `false` | `Explore` / `general-purpose` |
| `Task`, `AskQuestion` | `Agent`, `AskUserQuestion` |
| Run another pstack skill | `Skill` with `pstack:<name>` |
| `environment: "cloud"` | A git worktree on a new branch |
| Any role model, panel seat, or slug | `inherit-parent`: omit `model` and spawn `general-purpose`. One vendor is available, so skip the cross-judge and say so |
| `/deslop`, `control-ui`, `control-cli`, Bugbot, Cursor Automations | Not available. Write `Skipped in ZCode: <step>. <reason>.` and continue |

`<pstack>` is `~/.zcode/cli/plugins/cache/cursor-plugins/pstack/0.15.51`.
Skills resolve by name (`pstack:poteto-mode`, `pstack:architect`), so read
them from there rather than fetching.
