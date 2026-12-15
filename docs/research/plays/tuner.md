# Play 259 吉他调音大师 → TunerPage

FoloToy page: https://ai-passport.folotoy.cn/plays/259/ (id 259, author 新空气,
8 revisions, marked must-play). Source not published, remix not allowed: we
re-implement the behaviour from its description, five gallery shots and the
15 s video. This page also serves as OCTAVE's TUNE tool
(`docs/research/plays/octave.md` owns OCTAVE's other ten tools).

Evidence read: `/tmp/aipassport-dl/plays.json` (id 259),
`/tmp/aipassport-dl/small/tuner-0..4.png`, `/tmp/aipassport-dl/video-259/`
(video 14.97 s, 1080x1440 @30 fps; it is a marketing slideshow: three slides,
each showing the device running the play: ukulele tune screen, menu, guitar
standard tune screen).

## 1. Feature inventory

| # | Feature | Evidence | Status |
| --- | --- | --- | --- |
| 1 | Menu with three rows: 民谣吉他 / 尤克里里 / 和弦指法; selected row turns gold with a `>` chevron | tuner-0, tuner-1, video slide 2 | Certain (seen) |
| 2 | Title 吉他调音大师, battery pill `100` top-right | tuner-1 | Certain (seen) |
| 3 | Tune screen: tuning name pill top-left (民谣吉他 / 尤克里里), battery top-right | tuner-2, tuner-3 | Certain (seen) |
| 4 | Big note name (`A#2`, `B2`) and measured Hz (`115.5 Hz`); `-- Hz` when silent | tuner-2, tuner-3, video f-01 (`-- Hz`) | Certain (seen) |
| 5 | Needle bar: a horizontal track with tick marks and a red marker that sits at one end when far off | tuner-2 (marker far right while string A reads A#2, sharp side), tuner-3 (marker far left while string C reads B2, flat side) | Certain (seen); needle colour when in tune not seen — inferred green/金 near centre |
| 6 | Tuning name row `- 标准调音 -` between two dashes, i.e. switchable with the dashes acting as arrows | tuner-2, tuner-3 | Certain (seen as a label); the dashes as arrows is inferred |
| 7 | String row: letter per string with string number under it, guitar 6→1 left to right (`E6 A5 D4 G3 B2 E1`), ukulele `G4 C3 E2 A1`; active string highlighted | tuner-2 (A/5 highlighted, measured A#2), tuner-3 (C/3 highlighted, measured B2) | Certain (seen) |
| 8 | Active string is chosen **automatically** and octave-insensitively: measured B2 highlights the C string | tuner-3 | Certain (seen); "octave-insensitive" is the only reading of B2→C |
| 9 | Ukulele tuning is 标准调音; the Hz readout stays chromatic even in instrument mode | tuner-3, video slide 1 caption 标准弦音 G·C·E·A | Certain (seen); high-G re-entrant assumed, not stated |
| 10 | 民谣吉他 supports **eight tuning modes** (description: 八种调弦模式); video and gallery only show 标准调音 | description; video slide 3 caption 六弦标准调音页 | Certain that there are eight; the eight names are **inferred** (section 3.6) |
| 11 | Chord page 和弦指法: chord pill `C 1/18` (18 chords), a 6-string fret grid labelled 6..1 at the bottom, `x` muted string, `o` open strings, numbered finger dots; hint 上下切和弦，长按返回 | tuner-4 | Certain (seen); the 18 chord names are **inferred** (section 3.7); switching uses the device's up/down keys — we have none |
| 12 | No on-screen mention of 半音 chromatic or 小提琴 violin in this play | description | They exist only in OCTAVE's TUNE; we add them as our adaptation |
| 13 | Reference tone per string / all strings | Not in play 259's text; OCTAVE's TUNE states 参考音逐弦切换 | Inferred from OCTAVE; kept because a tuner without reference tone is half a tuner |
| 14 | Robot mascots, sky-blue theme | tuner-1..4 | Dropped: original-art rule; we use the magic-school night palette |

Keys: FoloToy devices drive everything with three physical keys; the video
shows no key-specific UI. Our pen has only power/Vol±(system volume), so all
interaction is touch (rule from `pen-hub` facts).

## 2. Fit on the pen

| Play feature | Fit | Verdict |
| --- | --- | --- |
| Menu page (3 rows) | The castle home is already full; a full menu page costs a push. We fold the play's three rows into one page: a mode chip strip (半音/民谣吉他/尤克里里/小提琴) on TunerPage and a 和弦 button that pushes ChordPage | Adapted — same choices, no extra page |
| Note + Hz readout | Direct: `pentools pitch` gives `note`, `f` (section 3.5) | Same |
| Needle bar | A 262 px horizontal track, marker `x = cents/50 * half-width`, green when `|cents| <= 5` | Same |
| OCTAVE strobe ring | Not in play 259; OCTAVE TUNE needs it (越准转得越慢，准了合拢变绿). One ring Item whose `rotation` advances by `cents`-proportional angle per frame; only a transform animates (GPU rule) | Added, fed from the same `cents` |
| Tuning switcher `- 标准调音 -` | Two ◀ ▶ pills in the header beside the tuning name; cycles the 8 guitar tunings | Same |
| String row with auto-detect | Six (or four) tap targets; auto mapping by pitch class with hysteresis; 自动 chip returns to auto after a manual tap | Same |
| 和弦指法 18 chords | ChordPage.qml, 320x170 grid with ◀ ▶; guitar and ukulele; tap 试听 strums the chord via `pentools synth chord style=strum` | Same; key-switching replaced by touch |
| Battery pill | Dropped — our pages set `hideStockStatusBar: true`; the castle home already draws a battery strip | Dropped |
| Reference tone | Half-duplex-safe: meter stops while the tone plays, resumes after (section 3.4) | Adapted |
| Portrait 1080x1440 layout | Our screen is 320x170 landscape; the play's stacked layout becomes horizontal (section 3.1 mockups) | Adapted |

## 3. Design

One QML file per page, ES5 only, magic-school palette (`ChatPage.qml`
conventions): background `#080c24`→`#151b42`, gold text `#ffe9ad`, accent
`#ffd35e`, muted `#8b94c8`, panel `#111638`, border `#3f4882`. Properties
`slidePopEnabled: true`, `hideStockStatusBar: true`,
`width/height = AppTheme.currentTheme.var_screen_width/height`. Entry point
(tile or music menu) is decided by the other agents' pages; both pages accept a
`startMode` property so OCTAVE can open TUNE directly.

### 3.1 TunerPage.qml

```
320 x 170
┌────────────────────────────────────────────────────────┐
│ [返回]  ◀ 民谣吉他·标准调音 ▶               [和弦指法] │ 24  header
│ [半音] [民谣吉他] [尤克里里] [小提琴]      [自动]      │ 20  mode chips
│ ┌────────────────────────────────────────────────────┐ │
│ │      A#2                        115.5 Hz           │ │ 44  note panel
│ │  ┌──────────────────────────────────────────────┐  │ │
│ │  │        ▏        ▎        ▎       ▕  ▐▌       │  │ │ 14  needle bar
│ │  └──────────────────────────────────────────────┘  │ │     (green ▐▌ in tune)
│ └────────────────────────────────────────────────────┘ │
│  ┌─────┬─────┬─────┬─────┬─────┬─────┐   ┌──────────┐ │
│  │  E  │  A  │  D  │  G  │  B  │  E  │   │ 参考音 ▶ │ │ 46  string row
│  │  6  │ *5* │  4  │  3  │  2  │  1  │   │ [全部]   │ │     + tone pills
│  └─────┴─────┴─────┴─────┴─────┴─────┘   └──────────┘ │
│ 拨一下 5 弦 A，把指针调进绿框                          │ 14  hint line
└────────────────────────────────────────────────────────┘
```

Vertical budget: 24+20+44+14+46+14 = 162 + 8 margins = 170. In 半音 mode the
tuning name shows `半音` and the ◀ ▶ pills hide; in 尤克里里/小提琴 mode the
string row shrinks to 4 cells and the tuning switcher hides (one tuning each,
标准调音 / G D A E).

Needle bar: track 262x14 px panel, centre tick, ±25/±50 ticks; marker 10x12 px
rounded rect at `x = 126 + cents * 2.36` (px per cent from ±50 = 126/50).
Colour: `#ff6b6b` when `|cents| > 20`, `#ffd35e` when `> 5`, `#7fe08f` when
`<= 5` (准了). When `on:0` the marker eases back to centre (one 80 ms
Behaviour on x) and the note shows `--`, Hz `-- Hz`.

Strobe ring (OCTAVE readout, same data): a 96 px Item holding 24 small rounded
rects arranged in a circle; only `rotation` animates. Per tick of the poll
timer: `ring.rotation += cents/100 * 14.4 * dt * 20` (14.4 deg/s per semitone
at 20 Hz refresh: 100 cents flat = 4 rev/min). `|cents| <= 3` for 0.5 s →
rotation freezes and segments turn `#7fe08f`. Needle and ring are two Items on
the same page; OCTAVE opens with `readout:"ring"`.

### 3.2 ChordPage.qml

```
320 x 170
┌────────────────────────────────────────────────────────┐
│ [返回]   [C] 第 1/18 个          [吉他] [尤克里里]     │ 24  header
│            ┌───────────────┐                           │
│        x   ┃   │   │   │ o │ o │   ← nut, strings 6→1     │
│            ┃   │ ① │   │   │   │                        │
│            ┃   │   │ ② │   │   │   130 px tall grid,    │ 130
│            ┃  ③│   │   │   │   │   6 cols x 4 frets     │ chord
│            ┃   │   │   │   │   │                        │ diagram
│            6   5   4   3   2   1                        │
│  [◀ 上一个]        [试听·扫弦]           [下一个 ▶]     │ 16  pills
└────────────────────────────────────────────────────────┘
```

Left/right swipe on the grid also changes chords; 试听 uses the chord's
standard-tuning pitches (`pentools synth chord notes=... style=strum`).
Ukulele tab draws the 4-string grid. Each dot is labelled with the finger
number; muted/open marks as in the play. OCTAVE's FRET reads the same data
file (3.7) and adds the root x type browser, so our page stays the "one chord,
big" view.

### 3.3 State machine

States: `IDLE` (page shown, no pipeline) → `LISTEN` (meter running) →
`TONE` (meter stopped, tone playing) → back to `LISTEN`. Plus `CHORDS`
(ChordPage pushed; meter keeps running in background or stops — v1 stops it:
`onDestruction` of TunerPage sends tuner-stop; chords need no meter).

| From | Event | Action | To |
| --- | --- | --- | --- |
| IDLE | Component.onCompleted | POST /tuner-start with mode JSON | LISTEN |
| LISTEN | Timer 100 ms | GET /state/tuner, update note/Hz/needle/ring/string row | LISTEN |
| LISTEN | tap 参考音 / 全部 | POST /tuner-tone | TONE |
| TONE | state shows `"tone":0` | POST /tuner-start (same mode) | LISTEN |
| TONE | tap 停止 | POST /tuner-tone-stop, then /tuner-start | LISTEN |
| LISTEN | tap mode chip / tuning ◀ ▶ | POST /tuner-start with new mode JSON | LISTEN |
| any | tap a string cell | lock string (manual), no process change | LISTEN |
| any | tap 自动 | unlock string | LISTEN |
| any | back / Component.onDestruction | POST /tuner-stop + /tuner-tone-stop (fire-and-forget) | gone |

Guards: `tuner-start` is idempotent (kills the previous pipeline first), so a
crashed page, a mode change and a reopen cannot leave two meters. The Timer
stops when `!visible` or the page is popped. Both pages keep
`slidePopEnabled: true`, so the stock slide-back gesture pops them and
`onDestruction` cleans up.

### 3.4 Shell pipelines and pen_cmd verbs

All verbs go through `pen_cmd.sh` on 127.0.0.1:18791; `PENT=/userdata/vibewand/unified/bin/pentools`,
`WORK=/tmp/vibewand-pen-cmd`, `U=/userdata/vibewand/unified`.

```
# tuner-start   body: {"mode":"guitar","tuning":"std","a4":440}
killall -q arecord pentools 2>/dev/null; rm -f $WORK/tuner.json
# mode → args from the table in 3.6 (min max thr rms lp hp)
arecord -q -D default -f S16_LE -r 16000 -c 1 -t raw |
  $PENT pitch r=16000 min=55 max=700 thr=0.15 rms=0.004 \
        lp=800 hp=40 a4=$A4 frame=2 o=$WORK/tuner.json >/dev/null 2>&1 &
printf '{"ok":true}\n'

# tuner-tone    body: {"note":"A2","dur":2.0}   or {"all":"std"} (uses tuning table)
killall -q arecord pentools aplay 2>/dev/null      # half-duplex: meter first
rm -f $WORK/tuner.json
printf '{"tone":1,"note":"A2","on":0}\n' > $WORK/tuner.json
( $PENT synth tone note=A2 dur=2.0 vol=0.8 timbre=pluck r=16000 a4=$A4 |
  aplay -q -D default -f S16_LE -r 16000 -c 1 -t raw >/dev/null 2>&1 </dev/null ;
  printf '{"tone":0,"on":0}\n' > $WORK/tuner.json ) >/dev/null 2>&1 </dev/null &
printf '{"ok":true}\n'
# "all" uses: $PENT synth chord notes="E2 A2 D3 G3 B3 E4" dur=1.2 gap=0.5 ...
# (one process for the whole round; same trailing tone:0 write)

# tuner-stop        killall -q arecord pentools; rm -f $WORK/tuner.json
# tuner-tone-stop   killall -q aplay; (no pentools synth process to kill: the pipe dies)
```

Background discipline follows `voice_once.sh`: `>/dev/null 2>&1 </dev/null &`
so the hook's popen returns at once. The tone write-back (`tone:0`) is a
subshell trailing command, so the page learns completion from the same state
file it already polls — no second request stream. `killall aplay` also stops
TTS if it was speaking (same behaviour as `stop-tts`); TTS is silenced anyway
while tuning.

Half-duplex rule (wand-protocol §7: capture and playback never overlap by
design): the meter is always killed before a tone starts, and restarted only
when `tone:0` appears. This is the correct UX regardless of whether full
duplex works, because while the pen plays the reference the mic would hear the
pen, not the guitar.

### 3.5 JSON

`$WORK/tuner.json`, rewritten by `pentools pitch` every hop (atomic tmp+rename
in `pt_state_write`), read by the page via `GET /state/tuner`:

```json
{"seq":123,"t":2.46,"on":1,"f":115.53,"fraw":115.40,"midi":46.93,
 "n":47,"note":"A#2","cents":-7,"clar":0.93,"rms":0.21,"pk":0.53}
```

(`f` is median+EMA smoothed; `fraw` is this frame's raw estimate; `cents` is
-50..50 around `n`. When `on:0`, `f`,`midi` are 0 and `note` is `-`.)

Page render rules, derived from the play's screenshots: big note = `note` as
measured (chromatic, sharps only, e.g. `A#2`); Hz = `f`, 1 decimal; needle
cents = `cents` in 半音 mode, else cents to the **active string's pitch class
at the nearest octave** (`delta = ((midi - midi_string + 6) mod 12) - 6`,
rounded); auto-detect maps by the same pitch-class distance, switching only
after 5 consecutive frames (100 ms) where the best string differs and
`clar >= 0.7`. The tone flag `tone:0/1` is written by the shell into the same
file (pentools never writes that field; no contention because the meter is
dead during TONE).

Silence: `on:0` → needle glides to centre, `--` / `-- Hz`, string row keeps
its active string, hint dims. Missing/empty file (before the first frame, or
after tuner-stop) → same as silence.

### 3.6 The eight 民谣吉他 tunings (proposed)

The common preset set of tuner apps (GuitarTuna, Fender Tune, Pano Tuner):
standard first, the two step-downs, the two drops, the three open tunings a
child's folk songbook actually uses. Sharps-only names, matching the play's
own `A#2` display.

| key | 中文 | strings 6→1 (midi) | Hz 6→1 | min max thr rms lp hp |
| --- | --- | --- | --- | --- |
| std | 标准调音 | E2 A2 D3 G3 B3 E4 (40 45 50 55 59 64) | 82.41 110.00 146.83 196.00 246.94 329.63 | 55 700 .15 .004 800 40 |
| ebd | 降半音 | D#2 G#2 C#3 F#3 A#3 D#4 (39 44 49 54 58 63) | 77.78 103.83 138.59 185.00 233.08 311.13 | 55 700 .15 .004 800 40 |
| drd | 降D | D2 A2 D3 G3 B3 E4 (38 45 50 55 59 64) | 73.42 110.00 146.83 196.00 246.94 329.63 | 55 700 .15 .004 800 40 |
| dad | DADGAD | D2 A2 D3 G3 A3 D4 (38 45 50 55 57 62) | 73.42 110.00 146.83 196.00 220.00 293.66 | 55 700 .15 .004 800 40 |
| opd | D调开放 | D2 A2 D3 F#3 A3 D4 (38 45 50 54 57 62) | 73.42 110.00 146.83 185.00 220.00 293.66 | 55 700 .15 .004 800 40 |
| opg | G调开放 | D2 G2 D3 G3 B3 D4 (38 43 50 55 59 62) | 73.42 98.00 146.83 196.00 246.94 293.66 | 55 700 .15 .004 800 40 |
| ope | E调开放 | E2 B2 E3 G#3 B3 E4 (40 47 52 56 59 64) | 82.41 123.47 164.81 207.65 246.94 329.63 | 55 700 .15 .004 800 40 |
| drc | 降C | C2 G2 C3 F3 A3 D4 (36 43 48 53 57 62) | 65.41 98.00 130.81 174.61 220.00 293.66 | 50 700 .15 .004 700 40 |

Mode tables for the other three modes (same key order):

| mode | strings | min max thr rms lp hp |
| --- | --- | --- |
| 半音 chromatic | (none shown; string row hidden, readout only) | 55 1100 .15 .004 0 40 |
| 尤克里里 ukulele | G4 C4 E4 A4 (67 60 64 69) = 392.00 261.63 329.63 440.00 | 170 600 .12 .004 1000 40 |
| 小提琴 violin | G3 D4 A4 E5 (55 62 69 76) = 196.00 293.66 440.00 659.26 | 180 800 .12 .004 1200 60 |

Ukulele assumes **high-G re-entrant** (标准调音 GCEA with the G above middle C,
the factory stringing). The pitch-class string mapping and the chromatic
readout already work for a low-G uke (G3 and G4 share a class); only the
reference-tone octave would be wrong, which is a v2 toggle.

The tables live as one ES5 array in TunerPage.qml (labels + midi numbers) and
one key=value file `/userdata/vibewand/unified/tuner.cfg` written by the page
into the tuner-start body, so the shell never parses QML.

### 3.7 和弦指法: the 18 chords

Six majors, seven minors, five sevenths — the first-position set a grade-4
folk book needs, and exactly 18 like the play's `1/18`:

```
C  D  E  F  G  A          Am Bm Cm Dm Em Fm Gm          C7 D7 E7 G7 A7
```

Each chord stores, per string high→low: fret (-1 muted, 0 open), finger
(0 none), optional barre fret. Guitar and ukulele shapes each, 36 rows total,
in `/userdata/vibewand/unified/data/chords.json`:

```json
[{"name":"C","inst":"guitar","frets":[-1,3,2,0,1,0],"fingers":[0,3,2,0,1,0]},
 {"name":"C","inst":"ukulele","frets":[0,0,0,3],"fingers":[0,0,0,3]}]
```

(frets listed string 6→1 for guitar, string 4→1 for ukulele; the render side
knows the order.) Compatibility with OCTAVE FRET: FRET reads the same
`chords.json`, adds the 12-root x 15-type expansion and the mirror setting;
shared are the file format, the fret/finger/barre conventions, the string
order, and the 试听 strum (`synth chord style=strum|arp`).

### 3.8 Pitch detection specification

Detector: YIN as already implemented in `pt_an.c` — difference function over
a 1024-sample window, cumulative-mean normalisation, first dip below
threshold, walk to the first local minimum, parabolic interpolation; at
16 kHz, hop = 320 samples = 20 ms → 50 frames/s (with `frame=2`, state writes
at 25 Hz; the page polls at 10 Hz, so nothing is lost).

Guitar tone handling (E2 = 82.4 Hz, fundamental often weaker than the 2nd
harmonic): (a) the cumulative normalisation penalises sub-period lags, which
suppresses octave-low dips; (b) the first-dip-below-threshold search never
jumps to 2T while T's dip is under threshold; (c) the low-pass pre-filter
(`lp=700..1000` in the tables) keeps the fundamental + 2nd harmonic and robs
pick noise of the energy that manufactures shallow T/2 dips — octave-high
errors (the pt_an.c header comment names this exact failure); (d) the
pitch-class string mapping is octave-blind by construction, so a residual
octave slip moves the needle but not the string row.

Gating and smoothing (existing pentools behaviour, kept): a frame is `on`
when `rms >= 0.004`, clarity >= 0.5 (or best-dip < 0.35); note = median of the
last 5 frames, then EMA 0.6 with a jump-reset past 1 semitone. Confidence for
string switching additionally requires `clar >= 0.7` for 5 consecutive frames.

Reference A4: `a4=440.0` default, passed through to both `pitch` and `synth`
from the tuner-start body; v2 stores a calibrated 415–446 value in
`unified/tuner.cfg` (OCTAVE parity).

Process shape: exactly the pipeline in 3.4 — `arecord ... -t raw |` into
`pentools pitch ... o=$WORK/tuner.json`, started and stopped by pen_cmd verbs,
never by QML. QML only does HTTP to the hook.

## 4. Needs

From `pentools` (consolidate with the other plays' needs):

1. `pitch` gains `frame=N` (write the state file every Nth hop; default 1).
   Everything else this play needs already exists: `r min max thr rms lp hp a4
   o echo`, the JSON fields `seq t on f fraw midi n note cents clar rms pk`,
   atomic state writes.
2. `synth tone note=D#2 ...` must parse sharp names (it does via `note_midi`);
   `synth chord notes="E2 A2 ..." style=strum|arp|block dur= gap=` and
   `timbre=pluck ring=` for the reference tones and chord previews.
3. Both `pitch` and `synth` honour `a4=` so a calibrated A4 stays consistent.
4. No new command, no new JSON field.

From the hook (`qt_load_hook.c`):

1. `GET /state/<name>`: serve `/tmp/vibewand-pen-cmd/<name>.json` without
   spawning a shell; name charset `[a-z0-9-]` (reuse `verb_word`), 404 with
   `{"ok":false,"error":"not_found"}` when missing, `Content-Type:
   application/json`, body <= 8 KB. Readers must never see a partial file —
   guaranteed by `pt_state_write`'s rename.
2. The verb whitelist must accept `tuner-start`, `tuner-stop`, `tuner-tone`,
   `tuner-tone-stop` (all already legal `[a-z-]` words; only pen_cmd.sh needs
   the cases).
3. No ordering guarantee beyond today's one-at-a-time is needed, because tones
   run in background, not inside popen.

From the shell (`pen_cmd.sh`): the four verb cases of 3.4, body parsing via
the existing `sqlite3 :memory: json_extract` pattern (mode/tuning/note/dur/all
fields, all whitelisted keys), the mode→pitch-args table (3.6) inlined as a
case statement, and `killall -q pentools` next to the existing `killall
arecord` idiom.

## 5. Risks and probes (pen not connected; each is one command)

| # | Risk | Probe (on the pen) | Go / no-go number |
| --- | --- | --- | --- |
| 1 | `arecord -t raw` unsupported (pipeline needs headerless PCM) | `arecord -q -D default -f S16_LE -r 16000 -c 1 -t raw -d 1 \| wc -c` | Go: 32000. Else fallback: arecord to a WAV file, `dd bs=44 skip=1` into pentools |
| 2 | Capture + playback collide worse than expected (tone start races a dying arecord) | `arecord -q -D default -f S16_LE -r 16000 -c 1 -t raw -d 3 >/tmp/a.raw &` then `aplay -q -D default /userdata/vibewand/unified/t.wav`; repeat 10x | Go: a.raw is 96000 bytes every time and aplay finishes. Else: add `sleep 0.3` after tuner-stop inside tuner-tone (already the design's shape) |
| 3 | 48 kHz playback nicer for the pluck tone but unproven | `pentools synth tone note=A4 dur=1 r=48000 \| aplay -q -D default -f S16_LE -r 48000 -c 1 -t raw` | Go: clean tone, no ALSA error. Else stay at 16000 |
| 4 | `/tmp` on flash, not tmpfs: 25 writes/s wears flash | `df /tmp \| tail -1` | Go: `tmpfs`. Else `frame=4` (12.5 Hz) or move state to `/dev/shm` if present |
| 5 | YIN octave errors / cents jitter on the real mic | `arecord -q -D default -f S16_LE -r 16000 -c 1 -t raw -d 5 \| pentools pitch min=55 max=700 thr=0.15 lp=800 hp=40 echo=1 o=/dev/null \| tail -30` while humming/plucking a held A2 | Go: last 2 s of `cents` within ±5 of one value, no octave jumps in `n`. No-go: retune `thr=0.10`, `lp=600`, and re-run |
| 6 | Octave error on a synthetic E2 (host-side, do it first) | `pentools synth tone note=E2 dur=3 timbre=pluck r=16000 > e2.raw`; `pentools pitch < e2.raw echo=1 o=/dev/null \| tail -5` | Go: `note":"E2"`, `n` 40. This is also the pentools regression test |
| 7 | CPU: YIN at 50 Hz must not outrun real time on a Cortex-A35 | `time (pentools pitch < e2.raw echo=0 o=/tmp/t.json)` for the 3 s file | Go: wall <= 3.6 s (1.2x real time). Else `frame=4` and/or `thr` window unchanged, and ask for a `win=512` option |
| 8 | Hook /state at 10 Hz adds latency to the UI | `time (for i in ...; do curl -4 -s http://127.0.0.1:18791/state/tuner >/dev/null; done)` 100x after the GET exists | Go: <= 5 ms each, 100/100 success. Else poll at 5 Hz |
| 9 | `aplay -t raw` unsupported | `pentools synth tone note=A4 dur=1 \| aplay -q -D default -f S16_LE -r 16000 -c 1 -t raw` | Go: tone heard. Else render WAV in pentools (`o=file.wav` need) |

## 6. Build order

v1 (this play, one PR-sized batch each):

1. Host proof of the DSP: probe 6 (synthetic E2, G2, D#2 → correct notes).
   Done-check: `tests/` fixture round-trips E2/A2/E4 through `pitch` with
   `echo=1` and asserts note + cents.
2. pentools `frame=` + probe 1/3/9 on the pen. Done-check: probes 1, 3, 9
   pass, numbers written into `docs/verification.md`.
3. pen_cmd.sh verbs + hook `GET /state/tuner` (probe 8). Done-check:
   `tuner-start` then 10 s of polling shows `on:1` frames while humming;
   `tuner-stop` leaves no `arecord`/`pentools` in `ps`.
4. TunerPage.qml v1: guitar std only, note/Hz/needle, auto-detect, silence.
   Done-check: page opens from the castle, needle moves with a plucked A, back
   gesture pops and stops the meter (probe: `ps` clean after pop).
5. Reference tone single + 全部 with the half-duplex sequence (probe 2).
   Done-check: tone plays, `tone:0` appears, meter restarts by itself.
6. Eight tunings + switcher + ukulele + violin + 半音. Done-check: switch
   标准调音→降D, pluck D2, needle centres; string row shows 4 cells on 尤克里里.
7. ChordPage.qml + chords.json (18x2) + 试听. Done-check: swipe cycles C→D;
   试听 strums C; ukulele tab draws 4 strings.

Later (v2): strobe ring wired for OCTAVE's TUNE entry, A4 calibration 415–446
persisted in `unified/tuner.cfg`, per-string green ticks remembering which
strings of a tuning are already done, left-handed mirror, low-G ukulele
toggle, 48 kHz reference tones if probe 3 passes with margin.
