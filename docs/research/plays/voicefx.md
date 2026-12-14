# Play design: 百变声灵 (the voice changer) for the TR205 pen

Source of truth: FoloToy play 835 (`community-91314d57`, author ddddd), its
instructions and description read in full from `/tmp/aipassport-dl/plays.json`,
character sheet from `/tmp/aipassport-dl/tiny/voice-0.png`. No published source
and the ESP32 firmware is of no use, so this is a re-implementation. Every name,
sprite and the page title here is ORIGINAL; only the twelve voice *types* are
kept, and the page is titled 声音魔法屋 so even the title is ours. Facts and
style: `pen-hub/AGENTS.md`, `docs/brief.md`, README ("One system"), the pages
and helpers of `pen-unified/`, `tests/test_unified.py`; pentools primitives
from `pt.h` (math, biquads, delays, LFOs; no FFT, no phase vocoder).

## 1. Feature inventory

| # | Key / moment | Original behaviour | Certainty |
| --- | --- | --- | --- |
| 1 | Power on | Title screen 百变声灵 ~2 s, then the changer opens by itself on the current character (12 total). | Certain (instr. 1) |
| 2 | Up / Down | Switch character; colour scheme and image change together. | Certain (instr. 2) |
| 3 | OK idle / recording | OK starts recording (max 7 s, level bars turn red); OK again stops and plays at once in the current voice. | Certain (instr. 3) |
| 4 | OK while playing | Pause; OK again resumes. | Certain (instr. 4) |
| 5 | Up / Down while playing | Switch character; the same clip replays instantly in the new voice — compare all voices on one take. | Certain (instr. 4) |
| 6 | After playback ends | Short OK replays; long OK discards, back to recordable (length unstated — inferred ~600 ms). | Certain / length inferred |
| 7 | Cap, offline | 7 s hard cap with auto-stop; fully offline. | Certain |
| 8 | Where the effect runs | Not stated; a weak MCU cannot shift live, so the original almost certainly renders offline per take and replays files. | Inferred (design follows) |
| 9 | Persistence, paused, discard | Inferred: starts on the first character, bar frozen while paused, no library or save. | Inferred |
| 10 | Voices | Exactly 12: squeaky-high, deep monster, metallic robot, old telephone, alien, drunk, choir, underwater monster, echoing valley spirit, ghost, reversed speech, toy duck. | Certain |

## 2. Fit on the pen

| Original | On the TR205 | Why |
| --- | --- | --- |
| Title screen 2 s | Same, ~1.2 s: gold title overlay fading out (opacity only). | Page entered by a tap; a long intro annoys. |
| Up / Down keys | Adapted: strip of 13 sprite cells (12 + 原声); tap selects; while playing, tap = instant replay in that voice. | No QML key events, touch only. 13 × 22 px + 12 gaps = 298 px < 320. |
| OK record/stop/pause/replay | Adapted: one big pill button relabelled per state (按下变声 → 停下 → 暂停 → 继续 → 再放一遍); hold 600 ms in playing/ended = 丢弃. | Touch replacement for OK and long OK. |
| Red level bars | Same, 12 red bars driven by polling (3.3). | The hook answers a POST only after the helper ends. |
| Immediate playback; instant switch; pause/resume | Same: all voices rendered offline after the take (3.4); switch = kill `aplay`, fork it on another file; pause = `kill -STOP`, resume = `-CONT`. | Same perceived behaviour; probe 1 bounds the dmix tail. |
| 12 voices | 12 + 原声 (own voice, no effect). | Comparing yourself with the spirits is the point; costs one copy chain. |
| multiDevice, "multiplayer" | Dropped. | One pen; friends take turns holding it. |

## 3. Design

### 3.1 Page mockups (320x170)

Idle — 尖尖鼠 selected (gold ring on its cell):

```
[返回]  声音魔法屋                          (320 wide, 170 tall)
  ####      尖尖鼠
##    ##    「吱吱！听我说话呀」 <- name + one line
  ####      (sprite 64x64 Canvas, 4px per cell)
(1)(2)(3)(4)(5)(6)(7)(8)(9)(10)(11)(12)(13) <- strip, 22x24 cells
+------------------------------+  ................
|         按下变声              |  level meter, idle grey
+------------------------------+
```

Recording: the button turns warm red and reads 停下（还剩 4 秒）, the strip
dims, the meter becomes 12 red bars following `level`. Playing — tap a cell =
replay in that voice; tap the button = 暂停/继续; hold 600 ms = 丢弃:

```
[返回]  声音魔法屋
  ####      岩壳魔像
##    ##    「……轰隆隆……」 (card, strip ring and bar in accent 13)
  ####
(1)(2)(3)(4)(5)(6)(7)(8)(9)(10)(11)(12)(13)
+------------------------------+  ██████░░░░░░░░░
| 暂停 (playing) / 继续 (paused)|  progress bar (hold = 丢弃)
+------------------------------+
```

Style: background gradient `#080c24`→`#151b42`; panels `#111638` border
`#3f4882`; text `#ffe9ad` / muted `#8b94c8`; the accent colours the card ring,
strip ring, button border and progress bar. Sprites are small Canvases painted
once per character change, never per frame; the intro animates opacity only;
ES5 only (`test_unified.py` regex).

### 3.2 State machine (page)

```
INTRO --1.2s--> IDLE
IDLE      tap button -> RECORDING        tap cell -> select only
RECORDING tap button -> RENDER           7 s elapsed -> RENDER (auto)
RENDER    helper renders voice <char>, starts its playback -> PLAYING
PLAYING   tap button -> PAUSED           tap cell i -> switch -> PLAYING(i)
          hold 600 ms -> DISCARD -> IDLE playback ends -> ENDED
PAUSED    tap button -> PLAYING          tap cell i -> switch -> PLAYING(i)
ENDED     tap button -> PLAYING (replay) hold 600 ms -> DISCARD -> IDLE
```

RENDER shows 魔法中… (slow opacity blink), normally 0.1–0.4 s — the selected voice only
(3.3). The back pill and `Component.onDestruction` run `vfx-cleanup` then `pop()`; the
progress bar is a page `Timer` against `dur`; no server-side position tracking.

### 3.3 Files and pen_cmd verbs

All state under `/tmp/vibewand-pen-cmd/` (tmpfs): `vfx/rec.wav` (the take,
≤ 7 s = 224 KB, header sizes stale while recording), `vfx/v<N>.wav` (rendered
voices, ≤ 2.9 MB total), `vfx/char` (current id), `vfx/rec.pid` `vfx/lvl.pid`
`vfx/play.pid` (arecord, sampler loop, aplay + end-watcher one line below),
`vfx.json` (state file, always tmp + `mv`, the `pt_state_write` pattern).
Verbs, all `POST http://127.0.0.1:18791/<verb>` with tiny bodies; `GET
/state/vfx` (planned hook feature, no shell) answers the same `vfx.json`:

| Verb | Body | Action | Answer |
| --- | --- | --- | --- |
| `vfx-start` | `"N"` | Kill old arecord/aplay/sampler; `rm -rf vfx; mkdir vfx`; write char; arecord 7 s; start level sampler. | `{"ok":true,"state":"recording","char":N}` |
| `vfx-stop` | — | Kill arecord + sampler; 0.3 s settle; < 5200 bytes → no_speech; render voice N, aplay it, render the rest detached. | `{"ok":true,"state":"playing","char":N,"dur":4.83,"ready":1}` / `{"ok":false,"error":"no_speech"}` |
| `vfx-play` | `"N"` | Kill aplay; wait ≤ 4 s for `v<N>.wav`; fork `aplay -q`; start end-watcher. | `{"ok":true,"state":"playing","char":N,"dur":...}` / `{"ok":false,"error":"not_ready"}` |
| `vfx-pause` / `vfx-resume` | — | `kill -STOP/-CONT $(cat vfx/play.pid)`. | `{"ok":true,"state":"paused"/"playing"}` |
| `vfx-discard` | — | Kill playback + watcher; `rm -rf vfx`; state idle. | `{"ok":true,"state":"idle"}` |
| `vfx-cleanup` | — | discard + kill any arecord/sampler. | `{"ok":true,"state":"idle"}` |
| `vfx-state` | — | `cat vfx.json`, the fallback until `GET /state/<name>` lands. | the state JSON / `{"ok":false,"state":"idle"}` |

The state file `vfx.json` is one whole line: `state` = idle|recording|playing|paused|ended,
`char`, `level` (peak of the last 200 ms / 32767, recording only), `ready`
(how many `v<N>.wav` exist; cells dim until ready), `dur` (seconds of the
current file), e.g. `{"ok":true,"state":"recording","char":2,"level":0.42,"ready":0,"dur":4.83}`.
The page polls every 120 ms while recording, once after each verb — never
otherwise. The level comes from the growing file while arecord holds the
capture device: the sampler loop backgrounded by `vfx-start` (pid `lvl.pid`)
runs every 120 ms `pentools level tail_ms=200 < rec.wav > $STATE.tmp; mv
$STATE.tmp $STATE` — `pentools level` prints the whole state line
(`level = peak/32767`; ≤ 224 KB re-read, fine at 8 Hz). Kill switch = pid
file, the pattern `voice-start`/`voice-ask` already uses.

### 3.4 Rendering strategy: all 13 at once, selected voice first

Two ways compared. (1) **Render all 13 once after the take** (2.9 MB /tmp): a
switch only kills `aplay` and forks it on another file — one fork plus aplay
start latency (probe 2, expected < 0.35 s); the render cost is paid once in
the background while the child already hears the selected voice. (2) **Render
on each switch**: a 7 s take is ~112k samples, a full chain costs roughly
0.1–1 µs/sample on a Cortex-A35, so one render is 15–300 ms (probe 3 decides);
streaming works (`pentools` writes S16 continuously, aplay could start on the
first ~40 ms), but a child hammers Up/Down and re-renders the same clip a
dozen times, each with a pipeline start hitch. Pick (1): the selected voice is
rendered synchronously inside `vfx-stop` (heard within ~0.3 s), the other 12
rendered detached in id order with `ready` counting up; `vfx-play` waits ≤ 4 s
for a not-ready file. Fallback if probe 3 says > 0.5 s a render: only the
selected voice at stop, render + stream on demand at switch. Every file is
normalised by `pentools fx` itself (4.3), so nothing clips and switching never
jumps volume.

## 4. The thirteen characters

Strip order high → low ("up feels higher"); ids are the `v<N>.wav` numbers.
`RESAMP r` = playback-rate resampling, linear interpolation: pitch × r,
duration ÷ r — pitch and speed move together, what a toy changer does and what
the original does (inventory 8); a 7 s take becomes 4.8–11.3 s, fine for a
toy, and `dur` reports the real length. Envelope follower below:
`env += a*(|x|-env)`, one-pole; LFOs: phase accumulator + `pt_sin`. Each sprite
label gives the character, its accent colour (card ring, button border,
progress bar) and palette letters a–e of its grid (16x16, one string per row,
`.` = transparent; Canvas, one fillRect per non-`.` cell, repainted only on
character change; strip cells = the grid at 1.5 px per cell). 原声 (1, accent
`#8b94c8`) has no sprite: a plain QML circle with 自己 inside.

### 4.1 Sprites

尖尖鼠 (2, accent `#ffb347`) — squeaky-high; a #ffb347 b #7a4314 c #ffe9c9 d #33200c e #f7a6b4:
```
................
..bbb......bbb..
.baeb......beab.
.baaab....baaab.
.baaaaaaaaaaaab.
baaaaaaaaaaaaaab
baaddaaaaaaddaab
baaddaaaaaaddaab
baaaaccddccaaaab
baaaaccccccaaaab
baaaeaaaaaaeaaab
.baaaaaaaaaaaab.
..bbbaaaaabbb...
....bbbbbbbb....
................
................
```

嘎吱鸭 (3, accent `#ffd93d`) — toy duck; a #ffd93d b #8a6a10 c #ff8c3a d #3a2a10:
```
................
.....bbbbbb.....
...bbaaaaaabb...
..baaaaaaaaaab..
..baadaaaadaab..
..baaaaaaaaaab..
..baaccccccaab..
.bbccccccccccbb.
.bbccccccccccbb.
..bbaaaaaaaabb..
...baaaaaaaab...
....bbaaaabb....
......baab......
.......bb.......
................
................
```

星尘来客 (4, accent `#7cffb2`) — alien; a #7cffb2 b #14532e d #0c1a12 e #ffd35e:
```
...e........e...
...b........b...
....b......b....
..bbbbbbbbbbbb..
.baaaaaaaaaaaab.
baaaaaaaaaaaaaab
badddaaaaaadddab
badddaaaaaadddab
baaaaaaaaaaaaaab
.baaaacddcaaaab.
..baaaaaaaaaab..
...baaaaaaaab...
....bbaaaabb....
......baab......
.......bb.......
................
```

铜齿傀儡 (5, accent `#7fd6ff`) — metallic robot; a #d98f4e b #5a3212 c #2a1a08 d #7fd6ff e #f2c084:
```
.......dd.......
.......bb.......
..bbbbbbbbbbbb..
..baaeaaaaeaab..
..baaaaaaaaaab..
..baaddaaddaab..
..baaddaaddaab..
..baaaaaaaaaab..
..baaccccccaab..
..baaccccccaab..
..baaaaaaaaaab..
..bbbbbbbbbbbb..
......baab......
...baaaaaaaab...
..baaaaaaaaaab..
..bbbbbbbbbbbb..
```

唱诗精灵 (6, accent `#ffd35e`) — choir; a #ffd35e b #7a5210 c #fff7df d #3a2a10:
```
......cccc......
....bbbbbbbb....
...baaaaaaaab...
..baaaaaaaaaab..
..baccccccccab..
..bacdcccdccab..
..bacccddcccab..
..bacccddcccab..
..baccccccccab..
...baaaaaaaab...
..baaaaaaaaaab..
..baaaaaaaaaab..
.baaaaaaaaaaaab.
.baaaaaaaaaaaab.
.bbbbbbbbbbbbbb.
................
```

回声仙子 (7, accent `#b39ddb`) — echoing valley spirit; a #b39ddb b #3a2c5c d #241a3e e #8b94c8:
```
..e..........e..
.e............e.
....baaaaaab....
...baaaaaaaab...
..baadaaaadaab..
..baaaaaaaaaab..
eebaaaaaaaaaabbe
.ebaaaaaaaaaabe.
..baaaaaaaaaab..
..baaaaddaaaab..
...baaaaaaaab...
....bbaaaabb....
......baab......
.....b....b.....
................
................
```

小雾灵 (8, accent `#dfe6ff`) — ghost; a #dfe6ff b #6b74a8 c #f7f9ff d #333c68:
```
................
....bbbbbbbb....
..bbaaaaaaaabb..
.bacaaaaaaaaaab.
.baaaaaaaaaaaab.
baaddaaaaaaddaab
baaddaaaaaaddaab
baaaaaaaaaaaaaab
baaaaaaddaaaaaab
baaaaaaaaaaaaaab
baaaaaaaaaaaaaab
.baaaaaaaaaaaab.
.baabbaaaabbaab.
.b..b....b....b.
................
................
```

深湖水妖 (9, accent `#4fc3f7`) — underwater monster; a #4fc3f7 b #123a5c c #bfeaff d #0c1a26 e #1b6fa8:
```
..c....c........
......eee.......
....bbbebbb.....
..bbaaaaaabb....
.baaaaaaaaaab...
.baadaaaadaab...
.baaaaaaaaaab...
.baaccccccaab...
.baaaddddaaab...
.baaaaaaaaaab...
..bbaaaaaabb....
....bbaabb......
.....baab.......
................
................
................
```

摇摇酒仙 (10, accent `#ff9d6b`) — drunk; a #ff9d6b b #5c2313 d #2b1208 e #c93a5c:
```
................
....bbbbbbbb....
..bbaaaaaaaabb..
.baaaaaaaaaaaab.
baabbdaaaaaabbab
baaaadaaaaaadaab
baaaeeaaaaeeaaab
baaaaaaaaaaaaaab
baaaaabbbaaaaaab
.baaaaaaaaaaaab.
..baaaaaaaaaab..
...baaaaaaaab...
....bbaaaabb....
......baab......
.......bb.......
................
```

古董喇叭 (11, accent `#c9a56a`) — old crackly telephone; a #c9a56a b #6e4d20 c #f2e3bd d #3a2a10 e #9c7c42:
```
................
....bbbbbbbb....
...baaaaaaaab...
..baeeeeeeeeab..
..baecccccceab..
..baecddddceab..
..baecddddceab..
..baecccccceab..
..baeeeeeeeeab..
...baaaaaaaab...
....bbbbbbbb....
.......bb.......
.......bb.......
....bbbbbbbb....
................
................
```

逆音小妖 (12, accent `#ff7ab8`) — reversed speech; a #ff7ab8 b #6b1438 c #ffd35e d #33102a:
```
.b..........b...
.bb........bb...
..bb......bb....
...bbbbbbbbbb...
..baaaaaaaaaab..
..badbaaaabdab..
..baaaaaaaaaab..
..baaccddccaab..
..baaaaaaaaaab..
...baaaaaaaab...
....bbaaaabb....
......baab......
.......bb.......
................
................
................
```

岩壳魔像 (13, accent `#9a86e8`) — deep monster; a #9a94d6 b #2c2547 c #575094 d #ffd35e:
```
................
....bbbbbbbb....
...baaaaaaaab...
..baaaaaaaaaab..
..baddaaaaddab..
..baddaaaaddab..
..baaaaaaaaaab..
..bacaaaaaacab..
..baccaaaaacab..
..bacaaaaaaaab..
...bbaaaaaabb...
..bbbbbbbbbbbb..
.baaaaaaaaaaaab.
baaacaaaaacaaaab
baaaaaaaaaaaaaab
.bbbbbbbbbbbbbb.
```

### 4.2 DSP chains (stage order, concrete numbers)

| id | Chain | Child hears | 7 s take → |
| --- | --- | --- | --- |
| 1 原声 | copy only. | yourself. | 7.0 s |
| 2 尖尖鼠 | `RESAMP 1.45` → HP 180 Q0.7 → peak +3 dB @3 kHz Q1.2. | fast, tiny, squeaky; words clear. | 4.8 s |
| 3 嘎吱鸭 | `RESAMP 1.3` → tanh x2.5 → mix BP 1250 Q1.6 (0.65) + LP 2800 of dry (0.35) → tremolo 24 Hz depth 0.5 shaped to power 0.6 (squarish quack) → HP 300. | honky squeaky quacking that flutters. | 5.4 s |
| 4 星尘来客 | `RESAMP 1.12` → ring mod carrier 140 Hz swept ±35 Hz @0.4 Hz (0.55 wet) → HP 240 Q0.7 → slapback 95 ms fb 0.28. | warbly, chirpy, not-human. | 6.3 s |
| 5 铜齿傀儡 | ring mod 58 Hz (0.7 wet) → crush 6 bit (step 512) → comb 26 ms fb 0.35 LP 3000 in loop → tremolo 12 Hz depth 0.12 → tanh 1.6. | metallic buzzing vowels, a robot reading your words. | 7.0 s |
| 6 唱诗精灵 | A dry x1.0; B delay 9 ms, wobble ±0.35% @0.7 Hz, g 0.8; C delay 17 ms, wobble ±0.5% @1.15 Hz, g 0.8; D `RESAMP 0.5`, HP 120, g 0.22; sum → delay 120 ms fb 0.45 LP 3800, mix 0.35. | you as a small singing group, slightly octave-deep. | 7.0 s |
| 7 回声仙子 | `RESAMP 1.15` → HP 200 → taps 190/295/430 ms g 0.42/0.30/0.20, each LP 2600; fb 0.4 on the 295 tap → shimmer chorus 6 ms @0.5 Hz. | your words flying back across a valley. | 6.1 s |
| 8 小雾灵 | `RESAMP 0.85` → vibrato ±3% @4.5 Hz → whisper: white HP 2000, gain 0.35 x env(τ40ms) → hall 97/151/227 ms fb 0.55 LP 3000, mix 0.45. | breathy, floating, faintly haunty. | 8.2 s |
| 9 深湖水妖 | `RESAMP 0.75` → LP cutoff 480 swept ±220 @0.33 Hz Q3.5 → tremolo 5 Hz depth 0.12 → 3 bubble chirps (250→650 Hz, 90 ms) at 1.2/3.4/5.6 s, g 0.10. | muffled wobbling mutter with bubbles, like talking in a lake. | 9.3 s |
| 10 摇摇酒仙 | `RESAMP 1.0` rate x(1+0.06·sin2π·1.2t + 0.03·sin(2π·0.37t+1.1)) → LP 3400 Q0.7 → tanh 1.3 → low shelf +2 dB @250. | swaying, slurred wobble, slightly muffled. | 7.0 s |
| 11 古董喇叭 | `RESAMP 1.02` with wow rate x(1+0.006·sin2π·5.5t) → HP 320 Q0.7 → LP 3300 Q0.7 → soft gate (env τ10ms > 250 else 0.25, release 120 ms) → crackle ~6 clicks/s ±0.10 FS 1–2 ms → noise bed HP 800 at 0.012 FS. | thin, crackly, drops out like grandma's phone. | 6.9 s |
| 12 逆音小妖 | reverse whole buffer → HP 150 → 60 ms fade-in at the new start (click guard). | the whole sentence backwards — instant giggles. | 7.0 s |
| 13 岩壳魔像 | `RESAMP 0.62` → LP 850 Q0.8 → LP 500 Q0.7 → low shelf +4 dB @110 → tremolo 9 Hz depth 0.15 → rumble 45 Hz sine 0.05 FS gated by env(τ80ms). | huge, slow, rumbling growl. | 11.3 s |

Ring mod, crush, gate, reverse, chorus layers and bubble events use only
add / multiply / delay / biquad / `pt_sin` / LFO accumulation — nothing
outside the declared primitives, no FFT anywhere.

### 4.3 Loudness (one rule for every character)

After the chain, `pentools fx` measures the whole output (the clip is in RAM)
and applies one gain: target RMS **3000** of 32767 (≈ −20.8 dBFS) so every
voice is equally loud; peak ceiling **29491** (0.90 FS);
`gain = min(3000/rms, 29491/peak)`; the final S16 write clamps as a backstop.
Measure-then-gain is a second pass over memory, not a second render. 原声 gets
the same normalisation, so even the child's own voice is levelled.

## 5. Needs from `pentools`, the hook and the shell

`pentools` (new `pt_fx.c`, declared as `fx_list`/`fx_run` in `pt.h`):

- WAV in/out: parse RIFF/fmt/data but do NOT trust the data-chunk size
  (arecord writes the real size only at close) — read to EOF; 16 kHz mono
  PCM16 in, canonical 44-byte-header WAV out; non-16 kHz = JSON error on
  stderr, empty stdout.
- Whole-clip buffer ≤ 9 s (144k samples ≈ 0.6 MB as f32) for reverse and
  measure-then-gain; resampler, playback-rate r 0.5..2.0, linear
  interpolation, with a per-sample rate-modulation input (wobble/wow/vibrato).
- Biquads LP/HP/BP/peaking/low-shelf, fixed per chain except 深湖水妖's swept
  LP (recompute coefficients at the ~5 Hz LFO — cheap); delay line ≤ 500 ms
  with feedback and in-loop LP (comb, taps, reverb, slapback); chorus = two
  modulated delay lines.
- LFO: phase accumulator + `pt_sin`; ring mod = sample multiply; tremolo =
  gain (1−depth+depth·osc), optional power shaping (duck); `pt_tanh` drive;
  bit crush = floor to a step; envelope follower (one-pole on |x|).
- Event sources: bubble chirps at fixed offsets (90 ms sine sweep).
- Normalise exactly as 4.3.
- `pentools level tail_ms=200`: WAV on stdin (same stale-header tolerance),
  prints `{"ok":true,"state":"recording","level":0.42}` — no shell, no files;
  `pentools info in=<wav>` prints `{"ok":true,"dur":5.4}` so the shell fills
  `dur` without float maths.

Hook (launcher session owns it): `GET /state/<name>` serving
`/tmp/vibewand-pen-cmd/<name>.json` with no shell — the level bar depends on
it; until merged the page uses the `vfx-state` POST fallback. No other hook
change: verb bodies stay ≤ 384 KB, far more than our 2-byte ids.

Shell: one new `voicefx_once.sh` with the 3.3 cases + one dispatch line in
`pen_cmd.sh` (`vfx-start|vfx-stop|vfx-play|vfx-pause|vfx-resume|vfx-discard|vfx-cleanup|vfx-state)`).
Background starts are detached `>/dev/null 2>&1 </dev/null &` so the hook's
`popen` never waits (the `speak_once.sh` pattern); kill order everywhere is
sampler → arecord → aplay → end-watcher, each guarded by its pid file plus
`killall -q`. `seq 1 13` is busybox; the render loop is
`pentools fx $i < rec.wav > v$i.wav`; state writes are whole-line printf to
tmp + `mv`. `VoiceFxPage.qml` ≈ 14 KB and `voicefx_once.sh` ≈ 7 KB are far
under the 49 KB USB limit; `pentools` rides the Wi-Fi tftp path.

## 6. Risks and what must be measured on the real pen

Nothing here can be measured now (the pen is disconnected) — each is an expectation to confirm.

| # | Risk | Probe (pen connected) | Go / no-go |
| --- | --- | --- | --- |
| 1 | `kill -STOP` pause leaves an audible dmix tail | `aplay -q t.wav & AP=$!; sleep 1; kill -STOP $AP; sleep 2; kill $AP` — listen what still sounds | tail < 0.6 s = go; else pause = kill + resume by piping `tail -c +N` into aplay |
| 2 | aplay start latency slows switching | `time aplay -q 0p2s.wav` ×5, subtract 0.2 s audio | median < 0.35 s = go |
| 3 | `pentools fx` too slow on the A35 | `time pentools fx choir < rec.wav > /dev/null` for the 3 heaviest chains | each < 0.5 s and 13 voices < 6 s = go; else lazy render (3.4) |
| 4 | Record right after playback drops the first 200 ms | `aplay -q t.wav; arecord -q -D default -f S16_LE -r 16000 -c 1 -d 3 out.wav`; compare first-0.2 s RMS vs rest | gap < 6 dB, no xrun spam = go |
| 5 | Killed arecord leaves a WAV the parser chokes on | `arecord -d 12 rec.wav & sleep 3; kill %1` then `pentools fx 1 < rec.wav > /dev/null` | exit 0, `info` dur ≈ 3 s = go |
| 6 | `GET /state/vfx` missing/slow while recording | `curl -s -o /dev/null -w '%{http_code} %{time_total}' http://127.0.0.1:18791/state/vfx` during a take | 200 in < 0.05 s = go; else POST fallback + 200 ms poll |
| 7 | Render starves the UI (same CPU) | render 13 voices while the page blinks; screenshots | frame gaps < 100 ms = go; else `renice` the render loop |
| 8 | /tmp and RAM pressure; busybox quirks | `free` + `du -s /tmp/vibewand-pen-cmd` around a full render; `killall -q arecord aplay; echo $?`; `top -b -n 1` while sampling | /tmp ≤ 3.5 MB, RAM drop < 5 MB, killall ok, sampler < 15% of a core = go; else sampler period 200 ms, split killall lines |

## 7. Offline test plan (Mac, no pen)

Build `pentools` for the host (`PT_HOST`, per `pt.h`). Numpy fixtures:
`tone220.wav` (7 s: 220 Hz + harmonics 1/0.5/0.25, vibrato ±1% @5 Hz),
`chirp.wav` (200→900 Hz log sweep, 4 s), `gate.wav` (tone dipping below the
gate threshold), `click.wav` (1 ms click). Measure duration, median frame
pitch (autocorrelation, 40 ms frames), RMS/peak, FFT sidebands,
cross-correlation. Pass criteria:

| Chain | Test | Pass |
| --- | --- | --- |
| all | `fx 1` round trip, gain 1; normalisation | payload byte-equal; every output RMS 3000 ± 300, peak ≤ 29491, no NaN |
| 2 尖尖鼠 | duration + pitch | dur 4.83 ± 0.15 s; pitch 319 ± 10 Hz |
| 3 嘎吱鸭 | duration + tremolo | dur 5.38 ± 0.2 s; RMS envelope modulation @24 Hz depth ≥ 0.3 |
| 4 星尘来客 | sidebands | peaks at f ± 140±35 Hz, −20..−3 dB vs neighbour |
| 5 铜齿傀儡 | sidebands + crush | peaks ±58 Hz around harmonics; ≤ 80 distinct magnitudes |
| 6 唱诗精灵 | chorus + octave | autocorr peaks 9 ± 2 ms and 17 ± 2 ms; 110 Hz energy ≥ −20 dB rel 220 Hz |
| 7 回声仙子 | echo taps (click) | peaks 190/295/430 ms ± 8 ms, gains 0.42/0.30/0.20 ± 0.05 |
| 8 小雾灵 | vibrato + whisper + tail | wobble ±3% @~4.5 Hz; 2–8 kHz noise envelope correlates > 0.5; click tail > 0 for 120 ms past input end |
| 9 深湖水妖 | duration, sweep, bubbles | dur 9.33 ± 0.3 s; centroid ≤ 650 Hz; centroid period ≈ 3.0 s; chirps 1.2/3.4/5.6 s ± 0.1 |
| 10 摇摇酒仙 | wobble | pitch wobbles ±6% ± 1% @~1.2 Hz; dur 7.0 ± 0.1 s |
| 11 古董喇叭 | band + crackle + gate | 4.5–8 kHz < −28 dB rel total; ≥ 5 clicks > 0.05 FS; gate.wav dips ≥ 12 dB |
| 12 逆音小妖 | reverse | corrcoef(out, reversed in) > 0.95 un-normalised; dur 7.0 ± 0.05 s |
| 13 岩壳魔像 | duration, pitch, darkness | dur 11.29 ± 0.3 s; pitch 136 ± 6 Hz; centroid ≤ 900 Hz; 45 Hz rumble ≥ −26 dB |

QML/shell side: a new `tests/test_voicefx.py` following the
`tests/test_unified.py` patterns — ES5 regex, the verb list in `pen_cmd.sh`,
`hideStockStatusBar`/`slidePopEnabled`, `pageStack.pop()`, `127.0.0.1:18791`,
`sh -n voicefx_once.sh`, and the sprite grids byte-equal to section 4.1.

## 8. Build order (done-check each) and v1 vs later

1. `pentools` fx skeleton: WAV in/out (stale headers), whole-clip buffer, copy
   chain, `level`, `info`. Done: round-trip identical; `level`/`info` valid JSON.
2. Chains 2, 3, 5, 11, then 4, 6, 7, 8, 9, 10, 12, 13. Done: every section 7
   row passes and loudness passes for all thirteen.
3. `voicefx_once.sh` + `pen_cmd.sh` dispatch; pipeline test on the Mac with a
   stub `pentools` echoing fixed JSON. Done: every verb answers its 3.3 JSON;
   leaving the page leaves no arecord/aplay/sampler alive.
4. Hook `GET /state/<name>` (launcher session) or the `vfx-state` fallback;
   `VoiceFxPage.qml` with the thirteen sprites and the state machine. Done:
   probe 6 passes; ES5 regex clean; sprites byte-equal to 4.1; page < 49 KB.
5. Deploy batch; run the probes on the real pen; numbers into
   `docs/verification.md`. Done: all go/no-go rows green.
6. Listen with the child: switch all 13 on one take, tune chain numbers once.
   Done: one take plays back in every voice at even loudness, no clipping at
   max volume.

v1 = exactly the above: thirteen voices, instant switch while playing, red
level bar, pause/resume, replay, long-press discard, 1.2 s intro. Later: star
three favourites to the strip front; a 谁最不像自己 badge from the spectral
distance of 原声 vs the current voice; the last three takes kept in /tmp; a
demo word per character on long-press of its cell.
