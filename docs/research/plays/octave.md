# OCTAVE 音乐工具箱 on the TR205 pen

Design for re-implementing FoloToy play 1170 "音乐工具箱 · OCTAVE" (author
Harry W) as one play on the Sogou TR205, inside the unified system
(`pen-unified/`, the castle). Read in full: the play page (description,
instructions, changelog), the author's manual at
`https://octave.yingzhenwang.com/card`, the five gallery images, and the
worktree files listed in the kickoff. The original targets a 240×320
portrait card with three physical keys; the pen is 320×170 landscape,
touch only. Behaviour and data are re-derived; no art or text is copied.

## 1. Feature inventory, certain vs inferred

Certain = stated on the play page or in the manual; inferred = the manual
left it open and this design fills it (each such item says so).

**Shell (certain).** Splash: title, 11-colour equalizer, manual QR; any
key/tap to home. Home is a vertical carousel of 11 tools plus 设置 that
remembers the last-used tool; order TUNE → HOLD → SCALE → CHORD → FRET →
BEAT → TAP → RANGE → SCOPE → EAR → DRONE → 设置. Three keys, fixed colours:
cyan adjusts the value (+1 top / −1 mid), green switches mode (hold mid
~0.5 s), white is the main action, long-press bottom returns home; in
CHORD/SCALE/FRET/DRONE hold top cycles back (their top marker half cyan
half green). First 2 s after opening a tool the footer reads 「长按下键返
回」; unused key words hide and their markers dim.

| Tool | Certain (page + manual) | Inferred / filled by this design |
| --- | --- | --- |
| 调音 TUNE | Strobe ring: sharp spins CW, flat CCW, slower as it closes; ±3¢ held 0.3 s → closes green. ±50¢ needle, cents+Hz. Modes 半音阶/吉他/尤克里里/小提琴 (default 吉他). A4 415–446 ±1 Hz; ref tone steps string (nearest first) or ±1 semitone; detection pauses while it sounds | The other agent's page; this play only opens it |
| 长音 HOLD | ≥2 s note → score. Views 轨迹 (~6 s)/仪表/历史 (last 12, avg, best). Readouts 偏差/抖动/漂移/颤音 (Hz+¢). Target auto or pinned C2–C6. Saved on leave; updates past 16 s; length never lowers the score | Score formula and metric windows (§3.2) |
| 音阶 SCALE | 14 scales on a chromatic circle (polygon) + degrees + two-octave piano; tonic→octave→tonic playback, synchronous highlight; tonic ±1 previews | Chip-row layout at 320 px |
| 和弦 CHORD | Route 15 chords → 6 progressions; hold mid fwd, hold top back; play once then style advances 柱式→扫弦→琶音 (word = next style); key ±1 applies from next chord; per-progression pattern + tempo; numeral track, voice leading | Concrete patterns/tempi (§4.3) |
| 指法 FRET | 12 roots × 15 types on guitar and ukulele, all exist. Dots with finger numbers (1食指–4小指), ring = root, bar = barre, ○/×, 「6品」 marker; note name + role (1/3/5/♭7, root orange) under each string; fifth omitted when strings run out; strum/arpeggio on click; guitar sounds +12 (speaker limit); ukulele reentrant high-G; left-hand mirrors | Voicing search + baked table (§4.5) |
| 节拍 BEAT | 20–300 BPM ±1 (hold top accelerates); 7 signatures; 4 subdivisions; pendulum sweeps a top gate each beat; footer 速度/拍号/开始 → 速度/细分/停止 | Accent grids; sync method (§3.7) |
| 敲击 TAP | Tap or clap; ring fills with stability, locks 「已锁定」 green, flashes at tempo; ±1 trim; hold mid hands tempo to BEAT; idle restarts | Estimator window (§3.8) |
| 音域 RANGE | Sing low→high; a semitone holds ~0.3 s to count. C2–C6 bar, glowing capsule, dot with hold arc; 最高/最低 (pop on record), 跨度, 声部 (span ≥ 7); 6 voice types; reset only, no playback (speaker < C4) | Octave rule, thresholds, added 童声 row (§3.3) |
| 频谱 SCOPE | Six modes: 绽放 (64 petals + note, default), 频谱 (32 bars + falling caps), 波形 (pitch-locked), 火花 (onset particles, colour from timbre), 音级 (12 classes, likely key), 电平 (dBFS + 8 s history). Gain ±3 dB −6..+30; freeze | State fields + smoothing (§5.4) |
| 练耳 EAR | Levels 音程→和弦→音级→旋律→节奏. Unlock when last 8 ≥7 correct and ≥8 attempts since last unlock; stats streak/best/last-8/accuracy. 音程 P8/P5/M3/m3 → 12; 和弦 triads → five sevenths; 音级 I–IV–V–I then one note, 1/3/5 → 12 degrees; 旋律 5-slot ordered fill, no undo, auto-replay on wrong, contour + tonic line reveal, stepwise→leaps→chromatics (♭7 ♭3 ♯4 ♭6 ♭2, ~¼ of questions ≤2, resolving by step), land on 1/3/5, one protagonist; 节奏 prep bar + one 4/4 bar at 72/80/88, 8 patterns → 8, beat 1 no rest, ≤1 rest, pattern ≤2 beats, protagonist; per-beat soft clicks; tonic plucks. 音程/和弦/音级 sound +12 vs keyboard | RNG recipe and layouts (§3.10) |
| 持续音 DRONE | Root + fifth + octave; 坦布拉/管风琴/弦乐/正弦; key ±1; ~0.5 s timbre crossfade; fade in/out, no clicks; example C3+G3+C4 = 130.8 Hz | Synthesis recipes, 跟唱 fallback (§3.11) |
| 设置 | Ten rows, auto-save: A4 (ref tone while tuning), 音量 0–10, 亮度 8 档, 闪烁 正常/减弱, 音名写法 ♯/♭/自动, 乐器, 惯用手, 语言 中文/English, 说明书 QR, 返回 | volume/brightness wiring (§3.12) |

Inferred by this design (the manual does not say): HOLD's score formula,
the voice-type thresholds, RANGE's octave-error rule, the progressions'
patterns and tempi, the accent grids, the fret voicing search, the tap
estimator, all synthesis recipes, and every layout — the original is a
portrait key-driven card, the pen a landscape touch slate, so controls are
re-mapped, not ported. The splash QR becomes a text row (no phone flow).

## 2. Fit on the pen: same / adapted / dropped

| Original | Pen | Why |
| --- | --- | --- |
| Splash + QR | Kept, simplified: title + 11 colour bars + 「口袋里的音乐工具箱」; QR dropped | No phone flow on the pen |
| 3 physical keys | Touch: value steppers (cyan), mode chips (green), one action pill (white/gold), back pill (gold), footer hint row in the three colours | No QML key events |
| Portrait carousel home | One 320×170 grid page pushed from the castle's second page | Same page stack, touch-first |
| All 11 tools | All kept, algorithms below | Nothing dropped |
| Strobe ring, pendulum, bloom | Transforms/opacity of few items | Weak GPU, 320×170 |
| Drone + simultaneous listening | 跟唱 button stops → records 4 s → scores → resumes (probe R2 may unlock direct overlap later) | RK817 overlap unproven |
| Save on leave | Same, through one shell verb (`octave-db`, sqlite kv) | QML cannot write files |
| Flashing equalizer | Static on 减弱闪烁; slow opacity pulse otherwise | Flicker setting honoured |

## 3. Design

Conventions from `ChatPage.qml`: gradient `#080c24→#151b42`, gold text
`#ffe9ad`, accent `#ffd35e`, muted `#8b94c8`, panel `#111638` border
`#3f4882`, back pill 52×22 at (6,3), header 28 px, `slidePopEnabled:
true`, `hideStockStatusBar: true`, ES5 JS only. Colour roles on top: value
**cyan `#35d6ff`**, mode **green `#43d98a`**, action **white `#fff7df`**
(the big pill stays gold `#ffd35e`, its label white when armed). Each page
ends with a hint row of three words in their colours (e.g. SCALE: 调 cyan
· 音阶 green · 播放 white). Live pages poll `GET
http://127.0.0.1:18791/state/<name>.json` (planned hook route, no shell
spawn) at 12 Hz (tune/hold/range/scope), 6 Hz elsewhere. All audio runs in
background pipelines started by verbs — the one-request-at-a-time server
is never held by sound. Pages highlight after `octave-play` returns `t0`
(+110 ms); BEAT re-snaps to a beat counter the synth writes.

### 3.1 Toolbox home (MusicHome.qml)

```
+------------------------------------------------------+
| <返回   音乐工具箱 OCTAVE          ♪ 十一合一 · 离线   |
| [ ▲▲ 调音 ] [ ～～ 长音 ] [ ✦  音阶 ] [ ♦  和弦 ]      |
| [ ▦  指法 ] [ ●  节拍 ] [ ✓  敲击 ] [ ⇡  音域 ]        |
| [ ∿  频谱 ] [ ◉  练耳 ] [ ≈ 持续音] [ ⚙  设置 ]        |
+------------------------------------------------------+
```

4×3 grid, tiles 74×42 at x=2, y=34, spacing 4; drawn glyph shapes,
original art only. Labels: 调音 长音 音阶 和弦 指法 节拍 敲击 音域 频谱
练耳 持续音 设置. Tap pushes the tool page; the last-used tile gets a gold
border (`octave-db` key `home_last`). No Timer at rest.

### 3.2 HOLD 长音

```
+------------------------------------------------------+
| <返回  长音稳定度                    目标 < 自动 > (cy)|
| ~~~~~~~~~ pitch track band, green when in tune ~~~~~~ |  y40..104
| ——————— target line (gold dashed) ———————             |
| 偏差+2¢  抖动6¢  漂移-3¢/分  颤音5.2Hz 19¢             |  y108
| [轨迹|仪表|历史](grn)  ⦿ 开始→停止(wp)  最近:87 ★★    |  y126
| 调(cy)      视图(grn)      开始/停止(wp)               |  y152 hint
+------------------------------------------------------+
```

`octave-start {"tool":"hold"}` spawns the §5 capture pipeline into
`pentools analyz hold -r 16000 -o /tmp/vibewand-pen-cmd/octave-hold.json`
in background; the page polls `state/octave-hold.json` at 12 Hz and draws
the trailing ~6 s of `{t,cents}` (≤120 2×2 px Rects). 停止
(`octave-stop {"what":"capture"}`) freezes; the last state carries the
final score. 历史 reads `hold_hist` from `octave-db`.

Metrics (window = frames with `rms > −42 dBFS`; hop 32 ms; live readouts
use the trailing 2 s and keep recomputing past 16 s). **偏差 off** =
median of (cents − target), sign kept. **抖动 wob** = robust std of (cents
− movingMedian(0.5 s)); the median removes 4–8 Hz vibrato. **漂移** =
least-squares slope of cents vs time, in cents/min. **颤音** = rate from
zero crossings of (cents − trend), amplitude = RMS of it, in cents.
**Score** = round(clamp(100 − min(40, 2·|off|) − min(30, 1.5·wob) −
min(20, 0.5·|drift_cpm|), 0, 100)) — length-independent (drift is a rate);
vibrato is never penalised, only reported; the manual's 100-point A3 at
0.1¢ satisfies it. Stars: ≥90 ★★★, 75–89 ★★, 60–74 ★, else ☆.

Target: `auto` follows the rounded midi of the median pitch; tapping the
stepper pins to the note just sung, further taps step C2–C6 semitones,
wrapping past the ends back to `auto`. Saved with the history on leave.
仪表 view = the four readouts as four static arc gauges; 历史 = 12 bars +
average line + best.

### 3.3 RANGE 音域

```
+------------------------------------------------------+
| <返回  音域测试                 最高C5  最低A2        |
| C6 ┌───────┐   正在唱: C4 (dot + hold arc)            |
|    │ ▒胶囊▒ │   跨度: 27 个半音                       |
| C4 │ ▒▒▒▒▒▒▒│   声部: 男高音 (span≥7 才出)            |
|    │        │                                        |
| C2 └───────┘   [ 清空重测 ](wp)                       |
| 做(cy)    —     清空(wp)                               |
+------------------------------------------------------+
```

`pentools analyz range -r 16000 -o octave-range.json` behind the same
capture pipeline. Rules (in pentools): gate `rms > −42 dBFS`, `clar >
0.6`; a semitone registers when frames within ±50 cents of it accumulate
≥0.3 s (gaps <0.2 s resume). **Octave/noise rejection**: a registered
semitone is discarded if (a) it sits ≥12 semitones below a registered
semitone whose clar was ≥0.05 higher and the low run is <0.5 s, (b) all
its frames had a parallel candidate one octave up with higher clar
(tracker subharmonic error), or (c) its run stayed below −38 dBFS (breath
noise). Span = max − min of registered semitones; classification only when
span ≥ 7. Only 清空 resets. Result saved on leave (`range_last`).

Voice table (adult bands by lowest registered semitone L, span S; matches
both published examples — A2–C5 (27) → 男高音, 24 → 男中音; inferred, easy
to retune):

| L (midi) | Condition | 声部 |
| --- | --- | --- |
| ≤ 40 | — | 男低音 |
| 41–55 | S ≥ 26 | 男高音 |
| 41–55 | else | 男中音 |
| 56–64 | S ≥ 24 | 女高音 |
| 56–64 | S ≥ 20 | 女中音 |
| 56–64 | else | 女低音 |
| ≥ 65 | — | 童声（只报跨度） |

The 童声 row is an addition for a grade-4 user (the original has only six
adult types); the bar stays C2–C6 so a child sees growth.

### 3.4 SCALE 音阶

```
+------------------------------------------------------+
| <返回  音阶与调式             主音 < C >(cy)          |
|   半音圆 r=46 cx=70 cy=78      级数: 1 2 3 4 5 6 7    |
|   12 dots, polygon on members  和声小调(grn chip)     |
| [ two-octave piano strip h=30, members gold ] y110    |
| [大调][自然小][和声小][旋律小][多利亚][弗里几][利底亚]  |  y146, 2 rows
| 调(cy)    音阶(grn)    播放/停止(wp)                    |
+------------------------------------------------------+
```

14 mode chips in two rows of 7 (44×16, green border; tap = pick — the
original's ± stepping maps to tapping chips). Tonic stepper plays a 0.25 s
blip. 播放 = `pentools synth scale --root <midi> --set <id> --rate 22050
--note 0.28` in background; the page knows the sequence and lights circle
dots + keys with a Timer chain from `t0+110 ms`; 停止 kills it. Data: 4.1.

### 3.5 CHORD 和弦

```
+------------------------------------------------------+
| <返回  和弦与进行    C大三   ●○○○○○○○○○○○○○○○○○○○     |
|   半音圆/piano as SCALE, chord tones gold              |
|   罗马数字轨道: I  V  vi  IV  (进行页)                 |
| 根音 < C >(cy)  [大三][小三][减三]…(grn, 3 rows)       |
| 弹法: 柱式→扫弦→琶音 (label = next style)              |
| [ 播放 C大三 ](wp)        进行页: [ 播放进行 ](wp)      |
+------------------------------------------------------+
```

Route: 15 chords then 6 progressions; a green 「和弦|进行」 chip pair
jumps (the original's hold-mid/hold-top walk maps to these chips + ◀▶
arrows). Chord page: play once in the current style, then the style
advances. Progression page: 播放/停止 runs the sequence; key stepper
applies from the next chord (page reads `state/octave-play.json`
`next_index`). Styles (events for `synth seq`, guitar register =
written+12): 柱式 all notes at once, vel 0.9, 0.9 s; 扫弦 staggered 30 ms
low→high; 琶音 up then back down, 130 ms per note, tails overlap.
Progression patterns/tempi: 4.3.

### 3.6 FRET 指法

```
+------------------------------------------------------+
| <返回  指法  C大三  [吉他|尤克里里](grn) ○○○○○○○○○○○○  |
|  琴颈图 132×96: 6 vlines, 4 hlines, nut               |
|   x ○ ●1 ●3 ●2 ●3 ●0   dots r=7, finger number inside |
|   E A D G B E   (note names, root orange)             |
|   1 5 1 3 5 1   (roles under names)                   |
| 根音 < C >(cy) [大三][小三]…(grn) [ 扫弦 ](wp)         |
+------------------------------------------------------+
```

Same root/chord selection as CHORD. Diagram 132×96 (strings 20 px apart, 5
frets); ○/× above the nut row; when position > 0 the nut thins and 「N品」
sits at the low-string side. Tap 扫弦 → strum events; next tap 琶音 (the
label shows the next style). Each sounding string pulses: the dot scales
1→1.15→1 and a ring fades (≤6 animated items). Ukulele: 4 strings.
Left-handed mirrors only the drawing. Voicings: section 4.5, baked offline
into `fret_voicings.json` (~25 KB) and read at page open — no runtime
search on the pen.

### 3.7 BEAT 节拍器

```
+------------------------------------------------------+
| <返回  节拍器       +100− (cy, big; hold + repeats)   |
|      ╱|╲  pendulum 120×96, pivot bottom-centre        |
|     ╱ | ╲  gate marks at top ±28°                     |
|    ╱  ●  ╲   100 BPM (gold, 28 px)                    |
|   拍号 4/4(grn)  ●●●● (pill per beat)   ♪(细分)       |
| [2/4][3/4][4/4][5/4][6/8][7/8][12/8] [ 开始 ](wp)     |
| 速度(cy)   拍号/细分(grn)   开始/停止(wp)              |
+------------------------------------------------------+
```

`octave-start {"tool":"metro","bpm":100,"sig":"4/4","sub":"q"}` spawns
`pentools synth metro --bpm 100 --sig 4/4 --sub q --rate 22050 --accent -o
… | aplay -q -D default -f S16_LE -r 22050 -c 1`; stop kills both (synth
fades 60 ms on SIGTERM). The synth rewrites the state each beat:
`{"beat":n,"t":ms}` when beat n's samples enter the pipe.

Pendulum sync despite the ~110 ms audio start: the page never free-runs.
When it sees `beat` change at local time L(n) it resnaps phase(n) = L(n) +
beat period · k (k = one constant pipeline offset, measured once), then
interpolates `angle = 28°·sin(π·phase/period)` on a 10 ms Timer — rotation
of one Item, static gate marks. Resnapping each beat absorbs both the
start offset and Timer drift; direction flips on beat parity; the arm
holds still until the first beat is observed (~250 ms, acceptable). Accent
pill gold, others muted; subdivision symbol at right; while running the
green row switches to 细分. Tempo stepper: tap ±1, hold − auto-repeats 400
ms then 80 ms (ES5 Timer).

### 3.8 TAP 敲测速度

```
+------------------------------------------------------+
| <返回  敲测速度   [敲键|拍手](grn)   120.0 BPM        |
|     ring r=56: fill = stability, locks green          |
|     「已锁定」 when locked; ring flashes at tempo      |
|   ±1 BPM (cy)        [ 敲 一下 ](wp, big)             |
|   [ 交给节拍器 ](gold, when locked)                   |
| 速度(cy)   交给(grn)   敲击(wp)                        |
+------------------------------------------------------+
```

Estimator (one timestamp list for both sources): keep the last 8
intervals; an interval enters only if within ±25% of the current median
(deviation ≥40% resets); idle >3 s resets. BPM = 60/median(interval), one
decimal. Stability = 1 − IQR/median; locked when ≥0.90 with ≥5 intervals;
then the ring closes green, shows 已锁定, and an opacity flash fires each
beat (Timer at the measured period, +110 ms). 交给节拍器 writes
`beat_bpm`; BEAT opens at it. Clap mode: `octave-start {"tool":"tap"}`
runs `arecord | pentools scope --onset -o octave-tap.json`; the scope
increments a `hit` counter per transient; the page timestamps counter
changes and feeds the same estimator. Taps and claps coexist.

### 3.9 SCOPE 频谱

```
+------------------------------------------------------+
| <返回  声音可视化  灵敏度 <−3dB>(cy)  ●●●●●● (mode)   |
| [        the visual, 200×96 panel                 ]   |
| A4 ✓ (bloom/音级 centre shows the note name)          |
| [绽放][频谱][波形][火花][音级][电平](grn) [冻结](wp)   |
+------------------------------------------------------+
```

`arecord | pentools scope -r 16000 --bands 32 --petals 64 --onset -o
octave-scope.json`, ~30 Hz rewrites (fields and smoothing in §5.4). Draws:

- 绽放: 32 thin Rects rotated around the centre (length = band ×34 px)
  plus a `scale: −1` mirrored clone → 64 visual petals, 32 nodes; centre
  text = `note`.
- 频谱: 32 bars 5 px wide + 32 peak caps (peaks arrive pre-decayed, §5.4).
- 波形: pitch-locked — state carries a 2-period snapshot (96 points) with
  a digest; one `Canvas` polyline repainted only when the digest
  changes, otherwise transform-shifted. Standing still, as the original
  promises.
- 火花: ≤24 particles; on `hit` spawn 6 at the centroid position; colour
  hue from `centroid`; each frame only x,y move and opacity fades.
  Disabled on 减弱闪烁.
- 音级: 12 chroma wedges on a circle-of-fifths ring, centre shows `key`
  (「C 大调?」); wedge brightness = chroma value.
- 电平: big dBFS digits + 40-px meter + an 8 s history line from `hist`.

灵敏度 offsets the dB normalisation (−6..+30, applied inside pentools).
冻结 stops polling; tap again resumes.

### 3.10 EAR 练耳

```
+------------------------------------------------------+
| <返回  练耳  [音程|和弦|音级|旋律|节奏](grn, scroll)   |
| [ 舞台: 键盘 C4..C6 / 5 填空格 / 4 拍格            ]  |  y32..100
| 定调轨道 I–IV–V–I    最近8题: ●●○●●○●●  连对3 最佳7 82% |
| [P8][P5][M3][m3][P4]…  card chips, 2 rows (unlocked lit)|
|                        [ 重放 ](grn) [ 作答 ](wp)      |
+------------------------------------------------------+
```

State machine: `ask` (question plays in background, slots grey) → `choose`
(chips active; 作答 fills/answers) → `reveal` (green/red + correct drawn +
auto-replay if wrong) → `next`. Card selection = direct tap (no cursor
state). Replay re-sends the same events. The page polls
`state/octave-play.json` until `done` before enabling 作答. All question
playback sounds one octave above the shown keyboard (events +12; keyboard
and names unchanged), per the manual.

Generation (rules certain; exact RNG recipe inferred). 音程 (12 cards m2
M2 m3 M3 P4 d5 P5 m6 M6 m7 M7 P8; start {P8,P5,M3,m3}; unlock order P4 →
M2 → m7 → M6 → d5 → M7 → m2): root random C4–B4, two notes melodic (0.5 s
apart) then harmonic (1.2 s). 和弦 (maj m dim aug, then 7 → maj7 → m7 →
m7♭5 → dim7): harmonic 1.4 s, root C3–B3. 音级: tonic random C4–B4;
I–IV–V–I at 0.5 s then the target note 1 s; cards = chromatic degrees,
start {1,3,5}, unlock order 2, 6, 4, 7, ♭7, ♭3, ♭6, ♯4, ♭2. 旋律: 5 notes
in T major; first & last ∈ {1,3,5} (inferred reading of 「旋律总落在 1、3
或 5 级」); stepwise walk at levels 1–5; levels ≥6 force ≥1 leap ≤M6; the
protagonist (a card from the unlocked set) must appear; unlocked
chromatics enter with p=0.25, ≤2, never first, each resolving by step to a
scale tone. Fill: the sounding slot flashes (position only); 作答 fills
the selected card into the next slot with a soft blip; no undo; after the
5th, judged instantly. Reveal: slots green/red with correct names, contour
(one Canvas path, drawn once) + faint tonic line, wrong fills as red
circles at their height; wrong → auto-replay. After reveal: 再听,
听自己的, 换级别 (chip row), 下一题 (action). 节奏: BPM ∈ {72,80,88}; prep
bar (4 woodblock clicks, first accented, dots pulse) then the bar; pattern
per beat from the unlocked set (start {四分, 两个八分, 四分休止}); beat 1
never a rest; ≤1 rest; one pattern ≤2 beats; protagonist included; soft
clicks (gain 0.15) mark every beat; rhythm = tonic plucks (wave `pluck`);
cards show drawn notation + name; judged after the 4th; reveal = timeline
(Canvas, once) with green dots at true onsets, red hollow circles above
the line for wrong picks (short red line for a wrongly chosen rest);
replay highlights them.

Progress per level `{unlocked, hist[8], streak, best, right, total,
attempts_since_unlock}` in `ear_音程`…`ear_节奏`. Unlock check after each
answer: last8 ≥7 correct AND attempts_since_unlock ≥8 → unlocked+1,
counters reset. No numeric score beyond streak/accuracy — as the original.

### 3.11 DRONE 持续音

```
+------------------------------------------------------+
| <返回  持续音     调 < C >(cy)   同心环 r 30/22/14     |
|   (rings pulse with rms via opacity only)             |
|   130.8 Hz · C3+G3+C4                                 |
| [坦布拉][管风琴][弦乐][正弦](grn)                      |
| [ 播放 ](wp)        [ 跟唱测一下 ](gold)               |
+------------------------------------------------------+
```

`octave-start {"tool":"drone","root":60,"timbre":"tanpura"}` →
`pentools synth drone --root 60 --timbre tanpura --rate 22050 | aplay …`;
stop = SIGTERM, synth fades 0.4 s (no click). Timbre/key switch = stop +
start with 0.2 s fade-in. Recipes (harmonics = (index, amplitude); root R,
fifth R+7, octave R+12): **坦布拉** plucked voices R/R+7/R+12, cycle 0.7 s
staggered 0.23 s, harmonics (1,1.0)(2,0.45)(3,0.28)(4,0.18)(5,0.10), decay
1.2 s, highs decay 1.5× faster, octave ±1.5 cent pairs. **管风琴**
sustained, (1,1.0)(2,0.5)(3,0.35)(4,0.2)(8,0.1), two ranks ±1.5 cents,
attack 80 ms, release 250 ms. **弦乐** voices −6/0/+6 cents, harmonics
1..10 ×1/k, attack 300 ms, vibrato 4.5 Hz ±4 cents after 1 s, release
400 ms. **正弦** sine + octave at −24 dB, attack 150 ms, release 300 ms.
Listening while it plays is assumed impossible (probe R2 decides): 跟唱测
一下 stops the drone, records 4 s against the drone root with the HOLD
pipeline, shows 偏差/颤音, then one tap resumes with a 0.2 s fade.

### 3.12 设置 (OctaveSettingsPage.qml)

Ten rows of 36 px, list scrolls with selection:

```
+------------------------------------------------------+
| <返回  设置                                           |
| ▸ 标准音A4   < 440 Hz >   (调的时候响参考音)          |
| ▸ 音量 < 10 >   ▸ 亮度 < 6 >   ▸ 闪烁 正常|减弱       |
| ▸ 音名写法 ♯|♭|自动   ▸ 乐器 吉他|尤克里里            |
| ▸ 惯用手 右手|左手   ▸ 语言 中文|English              |
| ▸ 说明书 (显示)              ▸ 返回 (回主页)          |
+------------------------------------------------------+
```

Value rows (A4/音量/亮度) tap into adjust mode (−/+ pills, tap the row
again to finish); A4 plays `pentools synth tone -f <a4> -d 0.6` on change,
throttled ≥1.2 s, re-ringing after the previous ended (the changelog's
fixed bug). 音量 calls `devManager.setVolume(v*10)` +
`configManager.volume`; 亮度 calls `devManager.setScrBrightness(level)` +
`configManager.brightness` — both exist in the stock app (confirmed in the
carved QML), so the system stays the source of truth and our db remembers
only the play's rows. 减弱 闪烁 gates SCOPE sparks and halves petal
response. Every change saves through `octave-db` on the spot.

### 3.13 Persistence (one verb, one file)

`/userdata/vibewand/octave/octave.db` — sqlite, `kv(name TEXT PRIMARY KEY,
val TEXT)`; written only inside `pen_cmd.sh`. Verbs: `POST /octave-db
{"get":["home_last",…]}` → `{"ok":true,"values":{…}}` (missing → null);
`POST /octave-db {"set":{…}}` → `{"ok":true}`. Pages load on
`Component.onCompleted`, save on back — the original's "saved on leave".
Keys: `home_last`, `hold_hist`, `hold_target`, `range_last`, `settings`
(a4, volume, brightness, flicker, naming, instrument, hand, lang),
`beat_bpm`, `beat_sig`, `beat_sub`, `tap_bpm`, `scale_root`, `scale_idx`,
`chord_root`, `chord_idx`, `chord_style`, `fret_root`, `fret_idx`,
`drone_key`, `drone_timbre`, `scope_mode`, `scope_gain`,
`ear_音程`…`ear_节奏`.

## 4. Tables as data

### 4.1 The 14 scales (`{id, zh, en, set}` from tonic)

| id | zh | en | semitone set |
| --- | --- | --- | --- |
| major | 大调 | Major | 0 2 4 5 7 9 11 |
| natmin | 自然小调 | Natural minor | 0 2 3 5 7 8 10 |
| harmin | 和声小调 | Harmonic minor | 0 2 3 5 7 8 11 |
| melmin | 旋律小调 | Melodic minor | 0 2 3 5 7 9 11 |
| dorian | 多利亚 | Dorian | 0 2 3 5 7 9 10 |
| phrygian | 弗里几亚 | Phrygian | 0 1 3 5 7 8 10 |
| lydian | 利底亚 | Lydian | 0 2 4 6 7 9 11 |
| mixolydian | 混合利底亚 | Mixolydian | 0 2 4 5 7 9 10 |
| locrian | 洛克里亚 | Locrian | 0 1 3 5 6 8 10 |
| majpent | 大调五声 | Major pentatonic | 0 2 4 7 9 |
| minpent | 小调五声 | Minor pentatonic | 0 3 5 7 10 |
| blues | 布鲁斯 | Blues | 0 3 5 6 7 10 |
| wholetone | 全音阶 | Whole tone | 0 2 4 6 8 10 |
| chromatic | 半音阶 | Chromatic | 0 1 2 3 4 5 6 7 8 9 10 11 |

Degrees row: 1 2 3 4 5 6 7 (accidentals drawn from the set, ♯/♭ per
音名写法). Playback always tonic→octave→tonic.

### 4.2 The 15 chords (`{id, zh, suffix, set}` from root)

| id | zh | suffix | set |
| --- | --- | --- | --- |
| maj | 大三 | (无) | 0 4 7 |
| m | 小三 | m | 0 3 7 |
| dim | 减三 | dim | 0 3 6 |
| aug | 增三 | + | 0 4 8 |
| sus2 | 挂二 | sus2 | 0 2 7 |
| sus4 | 挂四 | sus4 | 0 5 7 |
| six | 大六 | 6 | 0 4 7 9 |
| m6 | 小六 | m6 | 0 3 7 9 |
| dom7 | 属七 | 7 | 0 4 7 10 |
| maj7 | 大七 | maj7 | 0 4 7 11 |
| m7 | 小七 | m7 | 0 3 7 10 |
| m7b5 | 半减七 | m7♭5 | 0 3 6 10 |
| dim7 | 减七 | dim7 | 0 3 6 9 |
| add9 | 加九 | add9 | 0 4 7 14 |
| nine | 属九 | 9 | 0 4 7 10 14 |

### 4.3 The 6 progressions (root-agnostic; C-major example)

| id | zh | degrees | chords in C | bpm | pattern |
| --- | --- | --- | --- | --- | --- |
| canon | 卡农 | I V vi iii IV I IV V | C G Am Em F C F G | 80 | arpeggio 8ths |
| pop | 流行 | I V vi IV | C G Am F | 96 | block, 2 s/chord |
| jazz | 爵士 | ii7 V7 Imaj7 | Dm7 G7 Cmaj7 | 110 | strum, light swing (8ths 0.58/0.42) |
| fifties | 五十年代 | I vi IV V | C Am F G | 100 | block |
| blues | 布鲁斯 | 12 bars: I7×4 IV7×2 I7×2 V7 IV7 I7 V7 | 12 bars | 100 | strum, shuffle |
| sensitive | 感人 | vi IV I V | Am F C G | 88 | block |

(bpm/pattern inferred; each chord = one bar except pop/fifties/sensitive 2
s default.)

### 4.4 Time signatures and subdivisions

| sig | beats | accents |
| --- | --- | --- |
| 2/4 | 2 | strong, weak |
| 3/4 | 3 | strong, weak, weak |
| 4/4 | 4 | strong, weak, medium, weak |
| 5/4 | 5 | strong, weak, weak, medium, weak (3+2) |
| 6/8 | 2 dotted beats | accents on eighths 1 and 4 |
| 7/8 | 7 eighths | accents on eighths 1, 3, 5 (2+2+3) |
| 12/8 | 4 dotted beats | accents on eighths 1, 4, 7, 10 |

Accents: strong = high click gain 1.0, medium 0.7, weak 0.5; subdivision
clicks gain 0.3 at the lower pitch. Subdivisions: q 四分音符 (1/beat), e
八分音符 (2), t 三连音 (3), s 十六分音符 (4). For 6/8 and 12/8 the beat is
a dotted quarter; t is offered only on x/4 meters (inferred).

### 4.5 Fretting rules

String tunings (written midi): guitar E2=40 A2=45 D3=50 G3=55 B3=59 E4=64
(strings 6→1); ukulele G4=67 C4=60 E4=64 A4=69 (4→1, reentrant high-G).
Playback: guitar events +12; ukulele as written.

Voicing search (run offline on the Mac, baked to `fret_voicings.json`; 180
entries × 2 instruments):

1. Root string candidates: guitar {6,5,4}, ukulele {3,2,1}. Root fret `R =
  root − open[s]`; require 0 ≤ R ≤ 9 (0 = open-root chords like E, Am,
  ukulele C).
2. Fret window W = [R, R+3] plus open strings (0 allowed anywhere).
3. For every other string (strings above the root may end muted): for each
  interval i in the chord set mod 12, fret f is feasible when
  `(open[s]+f−root) mod 12 == i` and (`f==0` or `f∈W`); choose per
  string the feasible f minimising (f−R) then f; a shared tone goes to a
  lower string as the root, a higher string as the fifth.
4. Score: +100 per missing chord tone (double when the root is missing),
  +8 per muted string above the root, +4 per stretch unit (max−min fret
  of fingered strings), +3 per finger beyond 4, +1 per R (prefer low
  position), −1 per open string; +12 when R>0 and no barre is possible
  (barre = ≥2 fingered strings at fret R adjacent above the root
  string). Lowest score wins; ties → lower R.
5. Fingers: barre strings at R get finger 1; remaining fingered strings
  sorted by (fret, string) get 1,2,3,4 in order.
6. Roles: interval → label (0→1, 3→♭3, 4→3, 6→♭5, 7→5, 9→6, 10→♭7, 11→7,
  2→9, 8→♭6); root orange. When strings run out, omit the fifth first,
  then the ninth, noted under the name (「C9（省略五音）」).
7. Left-handed: mirror only the drawing.

Build-time checks (fail the bake if violated): guitar C maj = x32010
(032010, root s5), E maj = 022100, F maj = 133211 (barre), Am = x02210; G
maj = 320003 or 320033 (either by score); ukulele C = 0003, G = 0232, Am =
2000, F = 2010.

## 5. Needs from pentools, the hook and the shell

One consolidated list; additions marked **NEW**, each small.

1. **`pentools pitch`** (tuner agent's spec; consumed by TUNE/HOLD/SCOPE):
  add `"t"` (monotonic ms) to the state and rewrite at ≥20 Hz (hop ≤40
  ms); keep `f, midi, cents, note, clar, rms`.
2. **`pentools analyz hold`**: the §3.2 metrics; state `{t, phase, dur, f,
  midi, cents, note, clar, rms, off, wob, drift_cpm, vib_hz, vib_cents,
  score, stars}`. Gate −42 dBFS; live window 2 s; scoring ≥2 s; keeps
  updating past 16 s.
3. **`pentools analyz range`**: state `{t, lo, hi, span, cur, cur_hold
  (0..1), voice, voice_ok}` implementing §3.3.
4. **`pentools scope`**: state per frame (~30 Hz): `db` (attack 100 ms /
  release 350 ms), `peakdb`; `bands[32]` log-spaced 60 Hz–8 kHz
  normalised 0–1 with the sensitivity offset, rise 1 frame / fall τ=180
  ms; `peaks[32]` = max(band, peak−0.02) per rewrite (falling caps);
  `petals[64]` **NEW** (log interpolation of bands, for bloom);
  `wave[96]` pitch-locked 2-period snapshot + `wave_d` digest;
  `chroma[12]` 0–1; `key {root, minor, conf}` (Krumhansl on chroma);
  `centroid` 0–1; `hit` **NEW** cumulative onset counter (jump >8 dB
  within 60 ms, 120 ms refractory) — powers TAP clap and SCOPE 火花;
  `hist[80]` = last 8 s of dB at 10 Hz; `note` from the pitch track.
5. **`pentools synth tone`**: `-f Hz -d s -r 22050`.
6. **`pentools synth scale`**: `--root --set <4.1 id> --note s`, plays
  up+down.
7. **`pentools synth chord`**: `--root --type <4.2 id> --style
  block|strum|arp --strum 30`.
8. **`pentools synth metro`**: `--bpm --sig n/d --sub q|e|t|s --accent`,
  **NEW**: `-o state.json` rewritten per beat with `{"beat":n,"t":ms}`
  as the beat's samples enter the pipe; SIGTERM → 60 ms fade, exit.
9. **`pentools synth drone`**: `--root --timbre
  tanpura|organ|strings|sine`, continuous; stdin EOF or SIGTERM → 0.4 s
  fade-out, exit; fade-in 0.2 s. Recipes §3.11.
10. **`pentools synth seq`** **NEW, the one real addition**: reads JSON
  from stdin `{"rate":22050,"wave":"piano|pluck|wood|guitar","gain":0.9,
  "events":[[start_s, midi, dur_s, vel],…]}` → PCM on stdout. Waves:
  `piano` (harmonics 1..6 ×1/k, decay 1.6 s), `pluck` (1..5, decay 0.7
  s, brighter), `wood` (8 ms click bandpass ~1.8 kHz — rhythm
  woodblock), `guitar` (pluck; +12 by the caller). Bounds: ≤60 s, ≤512
  events. Powers EAR, CHORD progressions, FRET playback (SCALE aliases
  to it).
11. **Hook `GET /state/<name>`** (planned): returns
  `/tmp/vibewand-pen-cmd/<name>.json` with no shell; required at the
  rates above. Fallback if it slips: a `state-<name>` POST verb that
  cats the file (costs a shell per poll — gate live pages on probe R3
  first).
12. **Shell verbs in `pen_cmd.sh`** (answers ≤8 KB, heavy work always
  background): `octave-start
  {"tool":"hold|range|metro|drone|tap|tune",…}` kills the same-kind
  pipeline, spawns §3's pipeline with `nohup … &`, writes
  `octave-<tool>.pid`, answers `{"ok":true,"t0":ms}`; `octave-stop
  {"what":"capture|play|metro|drone|all"}` kills pidfile(s)
  (`arecord`+`pentools`+`aplay` group); `octave-play
  {"events":[…],"wave":…,"rate":22050}` writes `octave-play.in`, spawns
  `pentools synth seq < octave-play.in | aplay …` background, on exit
  writes `octave-play.json {"done":true}`, answers at once; `octave-db`
  §3.13. Nothing else: no python/jq/gcc on the pen; sqlite3 (JSON1) only
  inside the helper; every QML file <49 KB.

## 6. Risks and what must be measured on the real pen

The pen is not connected; no probe was run. Each row: probe then go/no-go.

| # | Risk | Probe (pen session only) | Go/no-go |
| --- | --- | --- | --- |
| R1 | Playback start latency breaks BEAT/TAP feel | `time sh -c 'pentools synth tone -f 440 -d 0.3 -r 22050 \| aplay -q -D default -f S16_LE -r 22050 -c 1'`, ×10 | Median wall ≤400 ms (BEAT resnaps anyway; TAP flash tolerates ≤150 ms extra) |
| R2 | Capture+playback overlap (DRONE 跟唱, SCOPE with click) | `arecord … -d 3 /tmp/a.wav &` then an immediate 3 s `aplay`; check captured RMS with one `pentools scope < /tmp/a.wav` | Both finish, RMS > −50 dBFS → direct overlap; else stop-listen-resume stands |
| R3 | `GET /state` cost at 12–20 Hz | 200 curl GETs timed; `top` for dicpen CPU under a 12 Hz QML poll | ≤8 ms each, dicpen CPU ≤30%; else lower rate or gate live pages |
| R4 | pentools pitch/analyz throughput on RK3326 | `pentools pitch -r 16000 < 10s.wav > /dev/null` timed; count state rewrites in 1 s | ≥20 rewrites/s with CPU headroom; else hop 48 ms (6 s track = 125 points) |
| R5 | `aplay` at 22050 through plug/dmix | tone 0.5 s at 22050 through `aplay -D default` | Plays cleanly; else all synth falls back to 16000 |
| R6 | QML Timer drift vs audio clock (pendulum) | Metro 60 s at 100 BPM, log `octave-metro.json`, compare page snap offsets | Post-snap error ≤40 ms; else resnap every beat (already designed) |
| R7 | Clap false/missed onsets | 10 claps at 1 m, 10 knocks, 10 s quiet; count `hit` deltas | ≥9/10 claps caught, ≤2 false in quiet; else 拍手 mode shows 「拍手不太灵，请敲键」 |
| R8 | sqlite write wear / stalls | 100 × 1 KB writes timed | Fine (writes rare); act only on ms-level stalls |
| R9 | Guitar/ukulele registers audibly wrong | Ear check of `synth seq` guitar +12 vs written on the small speaker | Adjust octave offset per instrument if it clips |
| R10 | 49 KB batch limit with voicings + pages | `wc -c` every batch file | Each <49 KB; voicings ≤30 KB else split per instrument |

## 7. Build order, each with a done-check; v1 vs later

All steps land in `pen-unified/` (+ `pen-batches/`), ES5-checked by the
extended `tests/test_unified.py`, batched by `tools/pen_batch.sh`.

1. **Verbs + db + state route.** `octave-db`, `octave-start/stop/play` in
  `pen_cmd.sh`; `GET /state/<name>` in the hook if not merged yet. Done:
  a `octave-db` set/get round-trips over curl; `/state/…` answers.
2. **`pentools synth seq` + waves.** Done: a 4-event C-major arpeggio
  plays on the pen (checks R5's rate).
3. **MusicHome + SCALE + CHORD.** Pure synth, no mic. Done: C major scale
  plays; C maj in all three styles; 卡农 runs through at 80 BPM with the
  numeral track advancing.
4. **FRET.** Bake `fret_voicings.json` on the Mac, assert §4.5 checks in a
  Mac-side test. Done: all 360 diagrams render and the worked checks
  match; strum and arpeggio sound.
5. **BEAT + TAP.** Done (needs the pen): pendulum stays ≤40 ms from the
  click for 60 s (R6); 8 taps lock 120 BPM ±1; 交给节拍器 opens BEAT at
  it.
6. **TUNE wiring + DRONE.** Done: the tuner opens from the toolbox; drone
  fades in/out without clicks; timbre switch gap ≤0.5 s.
7. **HOLD + RANGE** (needs `analyz`). Done: a sung 4 s A3 scores ≥90 with
  all four readouts; a 12-attempt history persists across re-entry;
  RANGE shows the capsule after a glide, classifies only ≥7 semitones.
8. **SCOPE.** Done: six modes render at 12 Hz without frame drops; freeze
  works.
9. **EAR** — biggest, last. Done: each level answers, unlocks fire on the
  8-of-10 rule, melody and rhythm reveals draw correctly, progress
  persists.

**v1** = steps 1–6, SCOPE with 频谱/波形/电平, EAR levels 音程/和弦/音级,
HOLD without the vibrato row. **Later**: SCOPE 绽放/火花/音级, EAR
旋律/节奏, voice-table tuning on the real child's voice, English labels,
减弱闪烁 refinements, ukulele reentrant voicing polish, 跟唱 direct
overlap if R2 passes.
