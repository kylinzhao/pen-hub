# Operating the home server through Hermes: measured limits

Measured on 2026-12-13 from 22:40 to 23:00 from the dev Mac with
`scripts/hermes_run.py` against `http://192.168.50.203:8642/v1`, model
`hermes-agent`. Each probe is one script in `deploy/203/probes/`; each run's
script and raw answer were saved under `sogou-wand/.audit/hermes/<probe>/`
outside the repository. Rerun one with:

```sh
uv run python scripts/hermes_run.py script deploy/203/probes/a_facts.sh --save /tmp/a
```

The envelope makes each run checkable without trusting the model: the script
carries the SHA-256 of its own text and refuses to run when what Hermes saved
differs, and its output comes back with a SHA-256 that is compared here.

## What the channel does

| Question (brief N4, N5) | Result | Probe |
| --- | --- | --- |
| Does Hermes save and run a script unchanged? | Yes, in all five runs that returned. No run refused on the integrity check | all |
| How long is one run? | 45.6, 88.4, 127, 187.7 s, and one of over 400 s. The script itself started 42 s and 145 s after the request in the two runs where that was visible | c, f, d, e, b |
| Does a script run to the end inside one turn? | Yes. A script that slept 40 s finished and its report came back 2 s later | e_long_task.sh |
| Does a file the script wrote stay? | Yes. `~/pen-hub/probe/written_by_c.txt` was still there in the next run | c, d |
| Does a process started in the background outlive the turn? | Yes. `nohup sleep 900 &` was still running in the next run | c, d |
| How much output comes back intact? | 3,680 bytes came back with two whitespace bytes changed (now tolerated by comparing a squeezed form). 6,930 bytes (`seq 1 1500`) got no answer within 400 s | a_facts.sh, b_output_size.sh |
| Can the server pull from the dev Mac? | Yes. 5 MB in 3 s with the same SHA-256 on both sides, from `python3 -m http.server` on port 9073 | f_pull_from_mac.sh |
| Can the server push to the dev Mac? | Yes. A POST to `tools/pull_server.py` on port 9072 arrived with the right hash | a_facts.sh |

So a batch on the server is one script that prints at most a few hundred
bytes, and that leaves anything longer in a file on the server or pushes it to
the dev Mac over HTTP. Work that takes minutes runs detached with a log, and a
later run reads the log. Every run costs one to three minutes before it even
starts, so batches are few and large.

## The server as measured (`a_facts.sh`)

- macOS **13.6.9** (22G830), x86_64, user `zhaoliang`, home `/Users/zhaoliang`,
  host `zhaoliagdeMBP28`. Hermes runs its commands in
  `/Users/zhaoliang/.hermes/hermes-agent`. The brief said 15.7.2; that number
  was wrong.
- 523 GB free on the data volume.
- `uv` 0.10.10 at `~/.local/bin/uv`, `git`, `ffmpeg` and `openssl` in
  `/usr/local/bin`, Python 3.11 at `/usr/local/bin/python3.11`, and `say`.
- Vision, VisionKit, AVFoundation and Accelerate are present, so the system's
  own text recognition is available to a Python process through PyObjC.
- The internet is reachable: `pypi.tuna.tsinghua.edu.cn` and `hf-mirror.com`
  both answered 200, so `uv sync` and the model download work from there.
- Listening on all interfaces: 1984, 2283, 5232, 53, 8000, 8554, 8642, 8765,
  8788, 8791, 8799, 8972, 8990, 9120. Port 8765 is taken, so nothing of this
  project may default to it. The ports this project was given, 80, 443, 8766,
  8767, 8780, 8783 and 8790, were all free.
- LaunchAgents already there include `ai.hermes.gateway`,
  `com.zhaoliang.hermes-dashboard`, `com.zhaoliang.hermes-dashboard-nginx`,
  `com.zhaoliang.caffeinate-keepalive`, `com.zhaoliang.sing-box` and others
  under `com.zhaoliang.*` and `com.moppy.*`. Nothing starts with
  `com.zhaoliang.pen-hub`.

## Left behind by the probes

`~/pen-hub/probe/` on the server holds three small files: `written_by_c.txt`,
`pulled.bin` (5 MB) and nothing else. A `sleep 900` started at 22:45:16 ended
by itself at 23:00:16.

## Not measured

- The longest a script may run inside one turn. Forty seconds is known to work.
- How long a detached process survives a reboot of the server: launchd answers
  that for the services themselves, not for a shell script.
- Whether Hermes's own terminal tool has an output limit below what it relays.
