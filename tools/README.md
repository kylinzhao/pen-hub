# Pen tools

Scripts that talk to the TR205 pen from a Mac. They lived in `../tools/`
outside any git repository until 2026-12-13 and are kept here so they cannot
be lost. `docs/research/first-build-session.md` has their measured details.

| Script | State | What it does |
| --- | --- | --- |
| `tr205_tftp_server.py` | working | Serves files to and from the pen over Wi‑Fi tftp, UDP 9069. Start it first |
| `backup_tr205.sh` | working, verified | Chunked backup of the pen's partitions over tftp |
| `flash_tr205.sh` | working | `stage`, `verify`, `host`, `hook-install`, `hook-remove`, `enter-wand`, `to-stock`, `status` |
| `push_tr205.sh` | working | Puts one file on the pen over tftp |
| `revive_tr205.sh` | unfinished | Points the pen's factory cloud at a revival gateway, the same result as upstream's `--enable-lan`. `status` runs; `stage` failed once and the cause was not read |
| `tr205_usblink.c` | experiment | Source of a USB endpoint drain that did not help. The compiled binary is not tracked |
| `pen_restart.sh` | working, verified 2026-12-15 | The stock app restarted through its wrapper, never by hand: it looks at who runs the app first, leaves another session's test alone, waits for the hook's answer and reads the panel's three files (`AGENTS.md`) |
| `pen_home_shot.sh` | working | The castle home's two pages drawn the same way, by the recorder's session |
| `pen_page_shot.sh` | working, verified 2026-12-15 | Draws one of our QML pages off screen with the pen's own Qt over the cable alone, with stubs for the stock app's singletons (`home_stubs/`, shared with `pen_home_shot.sh`), and brings the 640×340 picture back in 32 KB pieces |
| `keyprobe/keyprobe.c` | working, run on the pen 2026-12-17 | A freestanding aarch64 probe of the side keys, built by `keyprobe/build.sh` and run from the pen's RAM: it takes `/dev/input/event2` with `EVIOCGRAB`, times a press, reads the keys' ADC channel (`in_voltage2_raw`) and watches both at once. What it found is in `docs/research/plays/games.md` §1 and §13 |
| `pen_key_watch.sh` | working, run on the pen 2026-12-17 (no finger yet) | `pen_key_watch.sh SECONDS LOG`: runs the probe's watch on the pen from its RAM while a person presses every key of the body, and brings the log back. `scripts/analyze_keywatch.py LOG` reads it: each key's value on the channel, how long a press was held, its bounces, and how late the input layer reported it |
| `pen_sound_pipe.sh` | take-only tried on the pen 2026-12-17; the sound itself not yet | `pen_sound_pipe.sh DIR`: records the pen's microphone in periods of 64 frames while `pengame` plays a click a beat with no latency assumed, notes the capture's position against the wall clock, and brings the take back in 32 KB pieces. `scripts/analyze_soundpipe.py DIR` says how long a sound takes from the engine's clock to the microphone: the `latency` of `docs/research/plays/games.md` §4. Needs the volume above zero |

The SenseVoice model download lives in `scripts/fetch_sensevoice.py`.

Rules for using them against the real pen are in `AGENTS.md`. The pen's
factory backup is not in this repository and must never be pushed: it holds
Sogou's firmware and this one device's data.
