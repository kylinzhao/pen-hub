# Contract: the four music plays on the pen

What the four plays (`tuner.md`, `radio.md`, `voicefx.md`, `octave.md`) share
when they are built: where files live, how a page talks to the pen, what
`pentools` does, and who owns which file. Each play's design says what its
pages show and which verbs it needs; this file fixes the shape those verbs and
state files have, so that four people can build the four plays at once.

## 1. Where things live

| On the pen (`$U` = `/userdata/vibewand/unified`) | What |
| --- | --- |
| `libqthook.so` | The hook: `LD_PRELOAD` into `/oem/bin/dicpen`; serves `127.0.0.1:18791` |
| `pentools` | The audio engine, one static aarch64 program (sources `pen-unified/pentools/`) |
| `pen_cmd.sh` | The dispatcher: `POST /<verb>` runs `pen_cmd.sh <verb>` |
| `<play>_once.sh`, `radio_*.sh` | One helper per play, called by the dispatcher |
| `*.qml`, `PenKit.js` | The pages; `CastleRoot.qml` → `CastleHome.qml` (two pages: the castle's tiles, then the four plays) → a play |
| `data/*.json` | Tables: chords, fret voicings |
| `radio-stations.json`, `audio.cfg` | The station directory; the rate (`rate=16000`) every helper plays and records at |
| `$W` = `/tmp/vibewand-pen-cmd` (RAM) | `<name>.json` state files, `<name>.cfg` control files, `<name>.pid`, `<name>.log`, and the hook's `<verb>.in` request bodies |

In the repository everything is under `pen-unified/` and goes to the pen
through one batch, `pen-batches/unified-1/`: `make.sh` copies every page,
helper and data file and writes the manifest, so nothing has to be listed by
hand. `check.sh` is the pre-flight in the pen's RAM and runs the engine there
(it starts, makes a tone, hears it, changes a voice, and `aplay -t raw` plays)
before a byte reaches flash.

## 2. The hook

- `POST /<verb>`: the verb is `[a-z0-9-]`, at most 23 characters. The hook
  saves the body to `$W/<verb>.in` and runs `pen_cmd.sh <verb>` through popen;
  the helper's stdout, whole, is the JSON answer (at most 8 KB). One request
  at a time, so a verb that starts a sound returns at once and the sound
  reports through a state file.
- `GET /state/<name>`: `$W/<name>.json` as it is, no shell; `404` with
  `{"ok":false,"error":"no_state"}` until the file exists.
- `GET /health`.

## 3. Helpers (shell on the pen)

- busybox ash: POSIX, no `local`, no arrays, no `$'...'`. `curl` is always
  `curl -4`. `sqlite3 :memory:` with JSON1 is the JSON reader (`json_extract`,
  `json_each`, `readfile`), as `ask_once.sh` does it.
- A sound is a pipeline started by the helper and left behind:
  `arecord ... | "$PENT" pitch ... >"$W/<name>.log" 2>&1 </dev/null &`, with
  every pid of it in `$W/<name>.pid`, one a line. The verb that starts a sound
  first stops the previous one, so it can be called twice.
- Stopping: the consumer first (`aplay`, `gst-launch-1.0`, `pentools`), then
  the producer (`arecord`, `curl`); by pid file and `killall -q` of the program names
  this play owns. Never `killall curl`. The engine is never swept by name: it is
  fed by `arecord` or feeds `aplay` and ends with them, and `pentools` is also
  the name of what another play left running.
- The microphone is one device (measured 2026-12-15): a second `arecord` while
  one holds it fails at once with `Device or resource busy`, and a recorder lets
  it go about 140 ms after it is told to end. A verb that starts a capture
  answers `no_mic` (OCTAVE) or `meter_failed` (the tuner) when the recorder is
  gone before its first frame; a stop verb answers once nothing of the play
  runs, so the next play starts after the device is free.
- The microphone and the speaker do not overlap by design (RK817): stop
  `arecord`, `sleep 0.3`, then play; the other way round the same.
- A state file is written whole: one line into `<name>.json.tmp`, then `mv`.
- A page cleans up when it is left: the back pill and `Component.onDestruction`
  both send the play's stop verb, fire and forget.
- For the tests on a Mac the helpers take their tools from the environment:
  `PENT` (default `$U/pentools`), `ARECORD` (default `arecord`), `APLAY`
  (default `aplay`), `GST` (default `gst-launch-1.0`), and `WORK` for `$W`.
- Each play adds one line to `pen_cmd.sh`, in alphabetical order of its prefix:
  `tuner-*) exec "$UNIFIED/tuner_once.sh" "$verb" ;;`, and so on for `vfx-`,
  `radio-` and `octave-`. The body is read from `$WORK/<verb>.in`.

A note is `on` only once a whole window carries the sound: the first
trustworthy frame comes about 100 ms after a note starts, and none is given
for the last 30 ms of one. A page shows "--" until then.

## 4. Pages (QML)

- QtQuick 2.9 and JavaScript 5 only: no `let`, `const`, arrow function or
  template string. `tests/test_unified.py` holds the regular expression; each
  play's test applies it to its own files.
- A page is an `Item` with `width: AppTheme.currentTheme.var_screen_width`,
  `height: AppTheme.currentTheme.var_screen_height`, `property bool
  slidePopEnabled: true`, `property bool hideStockStatusBar: true`; it imports
  `qrc:/sogou/qmls/AppUI` and `qrc:/sogou/qmls/settings`; it opens with
  `PenSettings.pageStack.push(Qt.resolvedUrl("X.qml"))` and returns with
  `PenSettings.pageStack.pop()`.
- Look: `ChatPage.qml` (gradient `#080c24` to `#151b42`, text `#ffe9ad`,
  accent `#ffd35e`, muted `#8b94c8`, panel `#111638` with border `#3f4882`,
  pill buttons, back pill 52×22 at (6,3), header 28 px). On top of that a play
  may use its three role colours: value cyan `#35d6ff`, mode green `#43d98a`,
  action white `#fff7df`.
- Text: Simplified Chinese, short, for a child in grade 4. The pen's font is
  not known to have `♯ ♭ ♪ ♫ ●`: write `#`, `b` and words, and draw shapes
  with QML items instead of glyphs.
- Talking to the pen: `import "PenKit.js" as Kit`; commands with
  `Kit.post(verb, body, function(status, data) { ... })`; a live page polls
  with its own `Timer { interval: 83; repeat: true; running: visible;
  onTriggered: Kit.readState(name, function(frame) { ... }) }`, at most 12 a
  second. Nothing runs at rest: a Timer that is not needed is stopped.
- The GPU is weak: animate transforms and opacity of few items only.
- The entry pages, opened by the castle home's second page: `TunerPage.qml`,
  `OctaveHome.qml`, `VoiceFxPage.qml`, `RadioPage.qml`. Each accepts an
  optional `startMode` (string) property so another page can open it on a
  tool (`"tune"`, `"beat"`, ...).
- Each file under 49 KB, for the day only the cable works.

## 5. `pentools` 0.2

Arguments are `key=value`, after the command. PCM on stdin and stdout is S16
LE mono. A state file is rewritten whole (`o=`), every `frame=` frames.
`r=` is the rate (default 16000; helpers pass `audio.cfg`'s rate).

```
pentools health                                  {"ok":true,"pentools":"0.2"}
pentools fx-list                                 {"effects":["original","squeak",...],"ids":[1,2,...]}

pentools pitch   r=16000 min=55 max=2000 thr=0.15 rms=0.004 lp=0 hp=70 a4=440 frame=1 o=STATE [echo=1]
  {"seq","t","on","f","fraw","midi","n","note","cents","clar","rms","pk"}
  t seconds since the start; on 0 when silent or noise; note "A#2", "-" when off.
pentools analyz hold   [the same arguments] o=STATE
  the pitch fields and "phase":"idle"|"sing"|"done", "dur", "off" (cents), "wob" (cents),
  "drift" (cents a minute), "vib_hz", "vib" (cents), "score" (0..100, from 2 s), "stars",
  "track":[[t,cents],...] the last 6 s, at most 120 points.
pentools analyz range  [the same arguments] o=STATE
  the pitch fields and "lo","hi","span" in semitones (0 until found), "cur" (the note
  being held), "hold" (0..1 how far towards counting it), "voice" ("" until span >= 7).
pentools scope   r=16000 bands=32 gain=0 a4=440 frame=1 o=STATE [echo=1]   about 25 a second
  {"seq","t","on","note","db","peakdb","b":[32 bands 0..99],"p":[32 falling caps],
   "w":[64 wave points -127..127],"c":[12 chroma 0..99, C first],"root" (0 = C),"minor","conf" (0..1),
   "cent" (0..1),"hit" (onsets so far),"h":[80 dB of the last 8 s, newest first, -60 = silence]}

pentools synth tone f=440 | note=A4 | midi=69  dur=1.5 timbre=sine vol=0.8 r=16000 a4=440 ring=1
  timbre: sine organ string (held), piano pluck guitar tanpura wood (plucked; ring= multiplies the ring,
  guitar rings 3.5 s to -60 dB, pluck 0.7 s, wood is the metronome's short block)
pentools synth chord notes=C4,E4,G4 | 60,64,67  style=block|strum|arp step= dur=1.2 timbre= vol= r= a4=
  step: 0.022 between the strings of a strum, 0.32 between the notes of an arpeggio
pentools synth scale notes=... dur=0.3 gap=0.05 updown=0|1 timbre= vol= r= a4=
pentools synth seq    JSON on stdin; r=16000 a4=440
  {"rate":16000,"wave":"piano","gain":0.9,"events":[[start_s,midi,dur_s,vel],...]}
  wave: piano pluck guitar wood sine organ string; at most 512 events, 60 s; a bad key or
  a number out of range is refused (exit 2, no sound)
pentools synth metro bpm=120 sig=4/4 sub=1|2|3|4 vol=0.9 r=16000 cfg=CTRL o=STATE pace=0.2 max=0
  CTRL keys, read four times a second: bpm sig sub vol stop=1. SIGTERM, or stop=1,
  fades out in 60 ms and exits 0. STATE at every beat:
  {"seq","beat","bar","beats","sub","bpm","t"}   t = where the beat is in the sound, seconds
pentools synth drone midi=45 timbre=tanpura|organ|string|sine vol=0.5 r=16000 cfg=CTRL pace=0.2 max=0 a4=440
  CTRL keys, read twice a second: midi vol stop=1. Fades in over 0.2 s; SIGTERM,
  or stop=1, fades out over 0.4 s and exits 0

pentools fx <1..13 or name> [raw=0]     a WAV in, the same words in that voice out
  1 original  2 squeak  3 duck  4 alien  5 robot  6 choir  7 echo  8 ghost
  9 water  10 drunk  11 phone  12 reverse  13 deep
  The WAV header's sizes are not trusted: the data runs to the end of the file.
  Every voice ends at RMS 3000 and a peak under 0.9 of full scale.
pentools ts [auto=1]                    a transport stream in, the payload of its first elementary
  stream out: bare AAC frames. The pen's GStreamer 1.14.4 cannot demux a transport stream that
  carries no clock references, and the national and the Beijing stations are ones (2026-12-15);
  the radio's chain is feeder, pentools ts, gst-launch, pentools scope. With auto=1 what is
  not a transport stream passes through unchanged
pentools level tail_ms=200              a WAV in: {"ok":true,"level":0.42}  peak of its end
pentools info                            a WAV in: {"ok":true,"dur":4.83,"rate":16000}
```

`synth tone`, `chord` and `scale` take notes as MIDI numbers (`60,64,67`) or
as names (`C4,E4,G4`, `A#2`, `Bb3`); `a4=` moves them all.

## 6. Who owns what

| Owner | Files |
| --- | --- |
| The engine | `pen-unified/pentools/` and `tests/test_pentools.py` |
| The castle | `CastleRoot.qml`, `CastleHome.qml`, `PenKit.js`, `qt_load_hook.c`, the existing cases of `pen_cmd.sh`, `pen-batches/unified-1/` |
| The tuner | `TunerPage.qml`, `ChordPage.qml`, `data/chords.json`, `tuner_once.sh`, `tests/test_tuner.py` |
| The voice changer | `VoiceFxPage.qml`, `voicefx_once.sh`, `tests/test_voicefx.py` |
| The radio | `RadioPage.qml`, `RadioCityPage.qml`, `radio_*.sh`, `radio-stations.json`, `tests/test_radio.py` |
| OCTAVE | `OctaveHome.qml` and its tool pages, `octave_once.sh`, `data/fret_voicings.json`, `scripts/bake_fret.py`, `tests/test_octave.py` |

An owner changes only its own files, plus its one line in `pen_cmd.sh`.

## 7. What only the real pen can tell

`check.sh` covers the engine and each play's helper (it runs from RAM before
the batch is applied). The probes below ran on 2026-12-15; `docs/verification.md`
("The music plays") holds what they showed. The designs name a probe and a
go/no-go number for each risk, and the first of them, in this order:

1. `pen_batch.sh check unified-1`: the engine starts, makes and hears a tone,
   `aplay -t raw` and `arecord -t raw` work.
2. The rate: the same tone at `r=22050` and `r=44100` through `aplay`; clean,
   and `audio.cfg` is raised.
3. Capture and playback at once (the drone's 跟唱): record 3 s while a tone
   plays; a captured RMS above -50 dBFS means they overlap.
4. The radio pipeline of `radio.md` §5 R1 for 30 s.
5. `GET /state` 200 times, and the stock app's CPU under a 12 Hz poll.
6. A photograph of each page: there is no framebuffer screenshot.
