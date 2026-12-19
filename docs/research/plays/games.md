# Games on the TR205 pen: the contract and the designs

Status: the design of the night of 2026-12-17. Nothing of it is built yet. What
is measured says so; everything else is a plan. The four music plays have their
own contract (`contract.md`); this file is the one the games share, and it
repeats nothing of the old one that it does not change.

## 0. The owner's words, and the rules they make

| When | The owner said | What it makes |
| --- | --- | --- |
| 2026-12-15 | “所有的功能都应该优先采用物理按钮。不止是这个功能，所有的功能” (`docs/verification.md`) | the keys come first everywhere |
| 2026-12-17 21:00 | “能不能基于笔的硬件搞点节奏小游戏或者别的适合4年级及以上小孩的游戏 … 相对益智不上瘾的”, with the FoloToy AI Passport play library as the reference | the games come from that library, re-implemented with original names and art, as the four plays were |
| 2026-12-17 21:15 | of `/plays/849/` 节奏闯关 · COPYCAT CLUB and `/plays/279/` 节奏大师: “这两个我都要，但是我需要更多的歌单” | both, with more songs than the originals |
| 2026-12-17 21:20 | “优先利用硬件按钮啊，那么小的屏幕点了也费眼” | keys and ears carry a game; the screen shows a few big shapes or one line of large words |
| 2026-12-17 21:30 | “适合的开干，拉worktree” | the seven plays of §9, each in a worktree |

Rules that follow, beyond `AGENTS.md`:

- **Keys first.** The inputs are 音量加 and 音量减. The tip switch is a
  candidate for a third key until it is tried on the pen (probe P3). A page's
  on-screen buttons stay (a back pill of 56 by 44), and nothing needs them.
- **Ears before eyes.** A round is played by listening. Words a child must read
  are 16 px or more on a menu and 14 or more elsewhere; nothing a child must
  read is under 12; a thing that can be tapped is 44 px high.
- **Original art and names.** The plays publish firmware only (`esp-merged-0x0`,
  an ESP32 image): the mechanics are re-implemented from their descriptions,
  the songs and pictures are ours or in the public domain.
- **Defaults of mine the owner may overturn:** combo and multiplier as in the
  originals; no online board (the best results stay on the pen); a fifth and a
  sixth page of the home (§10).

## 1. What the pen gives a game (measured)

| Fact | Where it was read |
| --- | --- |
| `/dev/input/event2` `adc-keys` emits `KEY_VOLUMEDOWN` (114) and `KEY_VOLUMEUP` (115); the device tree also describes `KEY_ESC`, `KEY_NEXT` (`trans:ch->for`) and `KEY_PREVIOUS` (`trans:for->ch`), which nobody has pressed | `evtest` on the pen, 2026-12-15 and 2026-12-17 |
| `/dev/input/event3` `gpio-keys` emits `KEY_CAMERA` (212): the tip switch, 20 ms of debounce | the same |
| **the side keys are an ADC that the kernel polls every 100 ms.** A press written into event2 is handed to readers at the next tick of a 100 ms grid (six runs; the device tree says `poll-interval` 100), so a real press will reach the input layer between 0 and 100 ms late | `tools/keyprobe`, 2026-12-17 21:55 to 22:05 |
| the keys' channel is `/sys/bus/iio/devices/iio:device0/in_voltage2_raw` (the `adc-keys` node's `io-channels`: phandle `0xc0`, channel 2). Any process reads it: 52 µs a read (36 to 56, one in some thousands at 3 to 5 ms); at rest 1015 to 1023 counts, the scale 1.7578125 mV a count. A loop that reads it and sleeps 500 µs turns 1412 times a second | the same |
| the `input_event` time of event2 is the **wall clock**, not the monotonic clock (values like 1797515971 s), and the pen's wall clock was stepped by about a minute within an hour that night | the same |
| a reader that holds event2 with `EVIOCGRAB` is granted the grab while the factory app runs; with the grab held the app logged no key and stepped no volume over three written presses; a reader that polls sees an event 0.12 to 4.2 ms after its stamp (10 of 10 under 4.3 ms) | the same |
| the factory app learns a key through `DevManager`: a press is long after 0.48 s, a short one is announced when it **ends**, and then the app steps the volume (our `VolumeKeys.qml` puts it back) | measured 2026-12-15, presses written to event2 |
| the stock app runs as uid 0, so a helper it starts can open the key devices; `evtest` opened event2 and event3 from a second reader | 2026-12-17 |
| the launcher's `--watch-return` watcher (four taps = the old launcher) runs only with `UNIFIED="0"`; the app on the pen runs with the hook, so it is off | the pen's `/userdata/system/dicpen`, equal to the trunk's, 2026-12-17 |
| the engine's metronome places ticks by sample count; capture and playback run at once (the engine hears its own metronome) | 2026-12-15, `docs/verification.md` |
| `GET /state/<name>` costs p50 1.9 ms, p95 2.7 ms and answers at most 8 KB; the stock app takes 12.9 % of a core under a 12 Hz poll | 2026-12-15; `qt_load_hook.c`, 2026-12-17 |
| a page reads a table beside it with an `XMLHttpRequest` on `Qt.resolvedUrl` (`data/fret_voicings.json`, 9.7 KB) | `OctaveFretPage.qml` |
| **not measured:** how far a page's estimate of a beat is from the heard click; the pen sat at volume 0 on 2026-12-17 | probe P2 |

So a rhythm game cannot take its keys through `VolumeKeys.qml`: it would learn
of a press when the finger lifts, and the volume would step on every release.
It reads event2 itself while a round runs.

## 2. The key language

Every game page uses the same words for the same things.

**Outside a round** (menus, results), through `VolumeKeys.qml`:

| The child | The page |
| --- | --- |
| taps 音量加 | the next item (a gold frame moves down; at the end it wraps) |
| taps 音量减 | the previous item |
| holds either key (0.48 s) | the framed item starts |
| taps the item | the same |
| holds both keys, or taps 返回 | back; a round that runs is stopped first |

**During a round** (the engine owns the keys, §4):

| The child | The engine |
| --- | --- |
| presses a key down | a hit in that key's lane at once (音量减 = lane 0, 音量加 = lane 1) |
| holds either key for a second and a half | the round ends as `quit`: the way out a hand can always take, for the two keys sit on one resistive ladder and both down may read as a third voltage |
| holds both keys for one second, when the channel reads them as two | the same |
| taps 返回 on the page | the page sends the stop verb; the engine ends as `quit` |

Nothing is read from the screen while a round runs. If probe P3 shows the tip
reaches a page as a press without opening the scan page, the tip becomes the
confirm key of the menus and a third lane; until then no design depends on it.

## 3. The score

One JSON file a round, under `pen-unified/games/scores/<id>.json`, under 48 KB,
made by `scripts/bake_scores.py` from melodies and rules (§6 to §8) and never
by hand. Compact on purpose: one line, no spaces.

```
{"v":1,"id":"lanes-twinkle-normal","kind":"lanes","name":"小星星","bpm":112,"bpb":4,
 "countin":4,"len":64,
 "notes":[[t,d,l,m,v,w,f],...],
 "phases":[[0,"countin"],[4,"play"],[68,"done"]]}
```

- `kind`: `lanes` (节奏大师), `echo` (节奏闯关), `line` (跳舞的线).
- `t`, `d`: a note's start and length in beats from the first beat after the
  count-in; `countin` is how many beats of clicks go first; `len` the length of
  the scored part in beats.
- `l`: the lane. 0 is 音量减, 1 is 音量加, 2 is either key.
- `m`: the MIDI note; a percussion event names its pitch too (the block at
  three pitches). `v`: velocity 0 to 1. `w`: the wave (0 sine, 1 organ,
  2 string, 3 piano, 4 pluck, 5 guitar, 6 wood, 7 tanpura: the numbers of this
  table, which the bake and the engine share; `pt.h` numbers tanpura 6 and
  wood 7 for `pentools synth seq`, so a score is never fed to that).
- `f`, bits that add: 1 the player must hit it (a **judged note**); 2 a **demo**
  (it sounds in a `listen` phase and is never judged); 4 it sounds only when
  hit (the player's answer is the music); 8 with 4: a missed one sounds at a
  third of its velocity, so the tune goes on quietly; 16 a **cue** (always
  sounds: the 叮 before a turn, the 咚 of landing).
- An event with none of 1, 2 and 4 is **backing**: it sounds at its time.
- `phases`: the beats at which the round's phases begin, in order: `countin`,
  then `listen` and `answer` as often as an echo score needs them, or `play`,
  then `done` at `countin + len`.

## 4. The engine: `pengame`

A second freestanding aarch64 program beside `pentools`
(`pen-unified/pengame/pg_*.c`, built like `pentools` with Apple clang and
rust-lld from its own `build.sh`, and on the Mac with `cc -DPT_HOST` for the
tests). It links the engine's `pt_libc.c`, `pt_math.c`, `pt_sys.c`, `pt_io.c`
and `pt_synth.c` for the voices, the state file and the pacer, and brings its
own entry point, argument parsing and game. **`pentools` stays byte for byte
what it is**: the four plays and the other sessions' tests depend on it.

```
pengame run score=FILE [keys=/dev/input/event2] [grab=1] [latency=456] [o=STATE]
                [r=16000] [pace=0.2] [pw=60] [gw=140] [quit_ms=1000] [hold_ms=1500] [events=FILE] [fast=1]
pengame calib [bpm=100] [seconds=10] [latency=456] [keys=…] [grab=1] [o=STATE] [events=FILE] [fast=1]
pengame health                                            {"ok":true,"pengame":"0.1"}
```

- `run` reads the score, writes S16 LE mono PCM to stdout (the helper pipes it
  to `aplay -q -D default -f S16_LE -r 16000 -c 1`) at the pace the metronome
  keeps (`pace` seconds ahead of the sound).
- **Where the keys come from.** The kernel reports the side keys only every
  100 ms (§1), which a rhythm game cannot judge on, so the engine reads the
  keys' ADC channel itself (`keys=adc`, the default; `adc=PATH` names another):
  a read every 500 µs, a key down when three samples in a row read nearest to
  it, up when three in a row read nearest to no key, and the moment of the
  press is the first of the three, in the engine's own monotonic clock. The
  key a reading is nearest to, by counts: the device tree (`/proc/device-tree/
  adc-keys`, read on the pen on 2026-12-19) gives every key one voltage, the
  one it reads when pressed — 音量加 17000, 音量减 300000, the home key (412)
  624000, the menu key (407) 987000, ESC 1310000 µV, and a keyup at 1800000 —
  and the kernel gives a reading to the nearest of them: to 90 音量加 (lane 1),
  to 262 音量减 (lane 0), to 458 the home key, to 653 the menu key, to 884 ESC,
  above that no key. A finger read 音量加 at 8 to 11 and 音量减 at 165 to 195
  (§13, P1). The first engine took the keys' own voltages for the boundaries —
  171 counts is 音量减's — and read a held 音量减 as the other key; corrected
  before anything went on flash. The last three keys change nothing in the
  state and do not count towards the quit. `keys=<an evdev device>` is still
  accepted for a device that reports at
  once: `poll` on it, and the engine's own clock at the read, never the event's
  time, which on this kernel is the wall clock.
- `grab=1`: event2 is opened and taken with `ioctl(EVIOCGRAB)` for the life of
  the round and drained unread, so that neither the factory app nor any other
  reader sees a key: no step of the volume, no slider. The grab ends when the
  process ends, however it ends. A press written into the device by another
  process is dropped while the grab holds, so a round cannot be driven that
  way: only a finger or the ADC can.
- **Where a press is judged.** The engine notes, for every block it writes,
  the pair (monotonic ms `m`, sample `n`). A key that goes down at monotonic
  `k` is at score position `(n + (k − m) · rate / 1000) / rate − latency / 1000`
  seconds, in beats after the count-in. `latency` is the sound pipe (what
  `aplay`, dmix, the relay and the codec hold) and the player's own bias
  together, in milliseconds. The default is 456, what P2 measured on
  2026-12-19 (§13): sixteen clicks reached the pen's own microphone a median
  456 ms after the engine's clock said so, spread 2.7 ms, and no smaller
  buffer of `aplay` changed it. The helper and the three pages use the same
  number when nothing is saved; the calibration page (§5) trims a player's
  own bias from it.
- **Judging.** A judged note waits for a key-down in its lane (2 takes either)
  from `t − gw` to `t + gw`: inside `pw` it is 1 (perfect), else 2 (good). At
  `t + gw` with no key it is 3 (miss). A key-down with no open note in its lane
  is nothing: it changes no count and breaks no combo, and `last` says `j:0`.
  A press of a held key (a repeat, value 2) is ignored.
- **Sound of a hit.** A judged note with bit 4 sounds from the sample after the
  key-down. One with bit 8 sounds at a third of its velocity when it is missed;
  one without 8 is silent when missed. Every other event sounds at its time.
- **`line` scores.** The judged notes are turns. A turn missed by more than
  `gw` is a miss; `x` in the state is the line's place in beats. A miss ends
  the run (`ended:"crash"`) when the score says so: the bake gives a line score
  `"crash":1`.
- **The end.** At the `done` phase and half a second of tail the engine writes
  the last state with `ended:"ok"` and exits 0. SIGTERM, both keys down for
  `quit_ms`, either key down for `hold_ms` (1500; `hold_ms=0` turns it off), or
  `aplay` gone, fades out in 60 ms, writes `ended:"quit"`, exits 0.
- **`events=FILE`** replaces the key device for the tests: lines of
  `<ms from the start> <code> <value>`. With `fast=1` the clock is the file's
  time: the engine writes every block at once and judges as it goes, and what
  took a minute plays in a blink, with the same verdicts.
- **The state file** (`o=`), rewritten whole (`pt_state_write`) every 33 ms and
  at every verdict, one line:

```
{"seq":N,"t":<beats heard now, 3 decimals>,"w":<wall-clock ms when written>,
 "phase":"countin"|"listen"|"answer"|"play"|"done",
 "notes":"0123...",              one digit a judged note, in the score's order:
                                 0 open, 1 perfect, 2 good, 3 miss
 "combo":C,"max_combo":M,"score":S,"mult":1,"perfect":P,"good":G,"miss":M,
 "early":E,"late":L,"last":{"i":<index>,"j":1|2|3|0,"d":<ms, + late>},
 "hits":[<beats of the last 12 hits>],"x":<beats, line scores>,
 "ended":""|"ok"|"quit"|"crash","total":T,
 "acc":0..1,"grade":"S"|"A"|"B"|"C"|"D"}     the last two once ended
```

  `t` is what the ear hears at wall-clock `w`: a page draws a note at
  `frame.t + (Date.now() − frame.w) / 1000` and needs no constant of its own.
- **Score.** 节奏大师 as the original: a perfect 100, a good 50, times the
  multiplier `1 + min(3, combo / 10)`. 节奏闯关: a perfect 2, a good 1, no
  multiplier. 跳舞的线: the beats travelled. `acc` is `(perfect + good / 2) / total`;
  `grade` S from 0.95, A 0.90, B 0.80, C 0.65, else D.
- `calib` plays a click at `bpm` for `seconds` (wood, every beat, a bar accent),
  judges nothing and counts everything: at the end the state says
  `{"ok":true,"done":true,"n":<presses>,"mean":<ms, + late>,"sd":<ms>}`. The
  page offers `latency + mean` as the new latency.
- Size: the binary stays under 49 KB until the day the batch tool carries it
  in pieces, as it does for a file over 49 KB today.

## 5. The helper: `games_once.sh`

Busybox ash, POSIX, as `octave_once.sh` is: every field of a body is checked
against what it may be, a state file is written whole, the sound is a pipeline
left behind with every pid in `$WORK/game.pid`. The tools come from the
environment for the tests on a Mac: `GAME` (default `$UNIFIED/pengame`),
`APLAY`, `WORK`, `GAMES_DB` (default `/userdata/vibewand/games/games.db`).

| Verb | Body | Answer |
| --- | --- | --- |
| `game-start` | `{"id":"<id>","latency":<ms>,"hint":"ears"|"light"|"full"}` | `{"ok":true,"t0":<ms>}` at once, or `{"ok":false,"error":"busy"}` or `{"ok":false,"error":"no_score"}`; starts `pengame run … \| aplay`, the consumer's and the engine's pids in `game.pid` |
| `game-stop` | — | `{"ok":true}` once nothing of the round runs: `aplay` first, then the engine, by pid |
| `game-calib` | `{"bpm":100,"seconds":10,"latency":<ms>}` | `{"ok":true}`; the result comes in `$WORK/game-calib.json` |
| `game-db` | `{"get":[key…]}` or `{"set":{key:value…}}` | `{"ok":true,"values":{…}}`; keys `latency`, `hint`, `last:<kind>`, `best:<id>` (a JSON text) |

`id` is `[a-z0-9-]`, at most 40 characters, and must be a name in
`pen-unified/games/index.json`: the path is built from that and nothing else.
The pipeline is
`"$GAME" run "score=$UNIFIED/games/scores/$id.json" "latency=$ms" "o=$WORK/game.json" grab=1 keys=/dev/input/event2 | "$APLAY" -q -D default -f S16_LE -r 16000 -c 1`.
One line in `pen_cmd.sh`, in alphabetical order: `game-*) exec "$UNIFIED/games_once.sh" "$verb" ;;`.

A page does not fetch a score through the hook: `GET /state/<name>` answers
at most 8 KB (`qt_load_hook.c`, `send_state`), and a score is larger. The page
reads `games/index.json` and `games/scores/<id>.json` beside itself with an
`XMLHttpRequest` on `Qt.resolvedUrl`, as `ChordPage.qml` reads `data/chords.json`
and `OctaveFretPage.qml` its voicings; the best results come from `game-db`.
Every state file stays under 8 KB.

## 6. 节奏大师 (two lanes)

From play 279 (three lanes and three keys, 完美 / 良好 / 错过, combo, a multiplier,
five tracks). On the pen: **two lanes**, 音量减 on the left and 音量加 on the
right, a note's lane by the melody's register: below the tune's median pitch
is the left key, at or above it the right key. The child plays the tune: a
note sounds when it is hit, a third as loud when it is missed, so the song goes
on. 落日猫咪节奏大师 (1872) is a two-lane game of the library.

- **Songs** (`pen-unified/games/melodies/<id>.json`): `{"id","name","source",
  "bpm","style","melody":[[t,d,midi],…],"chords":[[t,beats,root_midi],…]}` with
  `source` saying `public-domain` (and who) or `original`. Twenty or more:
  小星星, 欢乐颂, 茉莉花, 两只老虎, 生日歌, 铃儿响叮当, 新年好, 康定情歌, 卖报歌,
  找朋友, 粉刷匠, 洋娃娃和小熊跳舞, 十个小印第安人, 伦敦桥, 玛丽有只小羊羔,
  划船曲, 蓝色多瑙河, 溜冰圆舞曲, 土耳其进行曲, 致爱丽丝, 卡农, 天鹅湖,
  四小天鹅舞曲, 小步舞曲, 摇篮曲 (勃拉姆斯), 友谊地久天长, 绿袖子, 桑塔·露琪亚,
  Korobeiniki, 美国巡逻兵, Je te veux, 匈牙利舞曲第五号, 军队进行曲 — and
  originals the bake writes: five in the pentatonic scale with `pluck` and
  `guitar` (古风), five in a minor pentatonic with `sine` and `organ` (电子),
  from a seeded generator, so that they are the same on every bake.
  Every public-domain tune that was checked against a score says which; one
  typed from memory says so. Nothing under copyright (天空之城, 沧海一声笑,
  让我们荡起双桨, 爱的罗曼史 …) is on the list.
- **Three densities** from one melody, by the bake: 稀 the notes on the beats
  (quarters), 中 those and the eighths on a beat's half, 密 every note. Each
  is its own score id: `lanes-<melody>-<easy|normal|hard>`.
- **The round**: a count-in of four clicks with 4, 3, 2, 1 on the page, then
  the song. The page shows two columns of bars falling to a line, the judged
  word (完美 in gold, 良好 in green, 错过 in grey) at 28 px, the combo at
  24 px, and nothing else. With `hint:"ears"` the bars are not drawn and only
  the word and the combo are: the tune is the chart.
- **The result**: the grade letter large, the score, 最大连击, and one line
  of where the presses were: 偏早 / 偏晚 / 很准 (from `early` and `late`).
  音量加 again, 音量减 back to the list.
- **The menu** (`KeyMenu`): the songs in the order of `index.json`, a row
  44 px high: the name at 16 px and, under it, the best grade and score at
  12 px; the density chosen on a second row of the same menu (稀 / 中 / 密),
  and the page says how many there are (3/31) and that there is more (a row
  cut off at the foot).

## 7. 节奏闯关 (echo with two keys)

From play 849: LISTEN, then YOUR TURN with two keys; CHOP, TRIO, CHOIR and
REMIX, four levels each; hints EARS, LIGHT, FULL; a clap mode in CHOP and
TRIO; a timing calibration. The song BACK PORCH SCAT and its five tiers are
the author's: we make patterns of our own with the same shape.

- **CHOP** (any key): a backing of two bars; the demo cuts it at certain beats;
  the child cuts at the same beats. I: the four beats of each bar; II: with the
  half-beats; III: syncopated (a beat and a half, the one-and); IV: denser,
  faster.
- **TRIO** (any key): the demo gives two hits; the child lands the third, at
  the same distance. I: quarters (hits on 1 and 2, the third on 3); II: halves;
  III: thirds (triplets); IV: a dotted pair (1 and 1.5, the third on 2) and a
  long wait before the pair.
- **CHOIR** (音量加 sings the high voice, 音量减 the low): the demo sings a
  phrase of high and low notes in a rhythm; the child answers with the same
  notes. I: four quarter notes; II: eighths; III: a run with a rest; IV: a
  sixteen-beat phrase that changes direction.
- **REMIX**: a phrase of each, chained; the phrases grow shorter and the tempo
  higher through I to IV.
- **The five tiers** of one song (`copycat-song-easy` … `-remix`): the three
  plays woven into one pattern of 32 beats, EASY at 90 BPM and REMIX at 132.
- **A round** is four phrases of listen and answer: the state's `listen` phase
  draws what the hint allows, `answer` draws the child's marks under the demo's.
  With `hint:"ears"` nothing is drawn in `listen`; `light` a lamp a beat;
  `full` the demo's blocks and a mark that walks the beats.
- **The result**: 过了 when seven notes in ten were hit (perfect or good), else
  再试一次; the best of a level is kept; 音量加 replays, 音量减 the list.
- **Clap mode** (second batch, after probe P4 said what a clap and a knock
  look like on the microphone): CHOP and TRIO take the microphone instead of
  the keys; the engine opens a capture beside the playback and counts a
  transient as a press.
- **The calibration page**: 音量加 starts `game-calib`, the child taps along
  with the click for ten seconds, the page shows 很准 / 偏早 N 毫秒 / 偏晚 N
  毫秒 and offers 保存.

## 8. 跳舞的线 (one key)

From play 1188: a line runs along a track; at each corner the child turns with
a key; a 叮 a beat before the turn and a 咚 at the landing; only a whole beat
missed crashes; three speeds; the best of a stage is kept. Original melodies
(`line-starlight`, `line-dunes`, `line-sea`, `line-neon`), each with a track
the bake lays on a grid of 16 px cells from a seeded walk: `notes` are the
turns (lane 2, bit 1 and 16 for the cues), `x` the distance.

## 9. The plays of the pen's own ground (keys, ears and voice)

These use no engine. The pen speaks with the page's `ttsManager.play(text,
"zh-CN" | "en-US")` as `DictationRunPage.qml` does; a spoken answer is
recorded with `arecord` while a key is held (as AI 聊天 talks) and sent where
`translate_once.sh` sends its WAV: at home the hub's, away `hear_once.sh`.
**At home the hub must run a release with the voice routes** (203 ran
`60906e5796b9` on 2026-12-16, without them): these four work against the hub
on this Mac now and on 203 after the home session's redeploy.

| Play | The child | From |
| --- | --- | --- |
| 听算口算 | the pen reads a sum; the child holds 音量减 and says the answer; the pen says 对了 or the right one, and shows the sum large. Ten a round, four grades of sums (表内乘除, 两位数乘一位数, 几百几十加减, 除数是一位数的除法), no clock, the wrong ones asked again | 口算小火车 158 |
| 单词自测卡 | the pen says an English word of a 词书 the child chose; the child says or writes what it means; a tap shows and says the Chinese; then 音量加 是 会了, 音量减 是 没记住, and a 没记住 word comes back in the same round | 四上单词记忆 2257, 单词记忆大闯关 2877; the words of `dict.db` (`books`, `bookwords`) |
| 古诗接句 | the pen says a line of a poem the child chose; the child holds 音量减 and says the next line; the pen says 接上了 or reads the right one. The poems: 小学生必背古诗词, each line checked against a text, with its pinyin for the match | 古诗填字游戏 776, 必背古诗词 1298 |
| 成语接龙 | the pen says an idiom; the child answers with one that begins with its last character or a homophone of it; the pen says 接上了 and reads it, or gives one after ten seconds. Three shelves of idioms by how common they are | 成语萌兽 157, 成语卡片 2050 |

An answer is matched with room for what a microphone and a child's speech do to
it: a number in Chinese characters or digits, a poem line by its pinyin without
tones (four characters in five right is 接上了), an idiom by its first
character's pinyin. The helper writes its result to a state file and answers at
once, as `translate_once.sh` does: the hook serves one request at a time, and a
round of speech takes seconds.

## 10. The home

A new function is a card the size of the others (`AGENTS.md`): a fifth page,
**游戏**, with 节奏闯关, 节奏大师, 跳舞的线 and 听算口算 (four wide cards), and
a sixth, **背一背**, with 单词自测卡, 古诗接句 and 成语接龙 (three tall cards).
The pager shows six diamonds. `title-4.png` and `title-5.png` are drawn in the
gilt of the other four, and the owner sees a picture of both pages from the
pen's own Qt before any batch carries them.

## 11. Pages

- One file a play: `CopycatPage.qml`, `LanesPage.qml`, `DancingLinePage.qml`,
  `MentalSumsPage.qml`, `WordCardsPage.qml`, `PoemChainPage.qml`,
  `IdiomChainPage.qml`; each opens from the home and holds its own menu and
  round, so no play is two pushes deep.
- Shared: `KeyMenu.qml` (the list of §6 driven by the keys, rows 44 px high,
  three visible, the framed one gold, a cut-off row at the foot to say there
  is more) and `GameKit.js` (pure functions: the verdict word and its colour,
  the place of a bar from `frame.t`, the parsing of a number, a poem line's
  and an idiom's pinyin match).
- As the plays' contract §4 says: QtQuick 2.9 and JavaScript 5 only
  (`tests/test_unified.py` holds the regular expression), a page an `Item` of
  the screen's size with `slidePopEnabled: true` and `hideStockStatusBar:
  true`, the look of `ChatPage.qml`, a back pill of 56 by 44 that stops what
  runs and pops, `Component.onDestruction` sending the stop verb too, nothing
  running at rest, a poll of one read at a time while a round runs.
- The screen stays lit for a round: `devManager.setScrBrightTimeTimerEnabled(false)`
  as the dictation pages do, and back on when the page goes.
- Hit boxes are stated in a test and looked at in a picture from the pen's Qt;
  a layout is verified only after a person has used it.

## 12. Tests

On the Mac, as `tests/test_octave.py` and `tests/test_dictation.py` are:

- `tests/test_pengame.py`: the host build; verdicts of `fast=1` runs against
  scripted presses (on time, early, late, a miss, an empty press, two lanes at
  once, both keys held = quit); the state's counts and score; a `line` score
  that crashes and one that ends; `calib`'s mean and sd; the binary under 49 KB.
- `tests/test_games_once.py`: every verb with the tools stubbed (a `GAME` that
  writes a state and waits; an `APLAY` that eats), `busy` while one runs, the
  stop order, an id that is not a name refused, the database round trip.
- `tests/test_bake_scores.py`: every score valid against §3, under 48 KB, the
  same on every bake, a lane to every judged note, every melody used, every
  public-domain melody's source named.
- `tests/test_game_pages.py`: JavaScript 5, the parser of `scripts/qml_syntax_check.sh`,
  the floors of `AGENTS.md`, a `KeyMenu` in every page, a back pill of 56 by
  44, the stop verb on destruction.
- `tests/test_voice_plays.py`: the helpers with the microphone and the hub
  stubbed; a number read from 二十四, 24 and 俩; a poem line matched with an
  ear's mistake; an idiom by its homophone; the data files whole (four
  characters an idiom, the poem lines in pairs).

## 13. What must be measured on the pen before a batch

| # | Probe | Go / no-go |
| --- | --- | --- |
| P1 | the keys while a round runs. **Done in part, 2026-12-17 21:52 to 22:05 (`tools/keyprobe`, from RAM, the pen at volume 0):** the grab is granted beside the factory app, and with it held the app logged no key and stepped no volume; a written press is handed over only at the next 100 ms tick and never to another process while the grab holds, which is why the engine reads the ADC (§4); the channel reads in 52 µs and sits at 1015 to 1023 at rest. **Done with a finger, 2026-12-19 15:19 to 15:24 (`tools/pen_key_watch.sh 300`, the owner's 23 presses: `docs/evidence/2026-12-19T1525-keywatch.log`):** the channel falls in one reading and rises again in about four, so no boundary is crossed slowly; 音量加 reads 8 to 11; 音量减 reads 165 to 195 (one reading of 173 to 195, then 165 to 170); the input layer told the same presses 0 to 99 ms after the channel changed, and said ESC once in the middle of a release. The bands of §4 were wrong until then and were corrected from this log with the device tree's own numbers. Not seen: both keys together | a press seen within 5 ms of the ADC's first change (the engine dates it at the first of three samples, 1 ms) ✓; the bands of §4 corrected from the log ✓ |
| P2 | the sound pipe. **Done 2026-12-19 15:11 at 86 % volume (`docs/evidence/2026-12-19T1511-soundpipe.txt`): 16 of 16 clicks heard, the sound reaches the microphone a median 456 ms after the engine's clock says so, spread 2.7 ms (452 to 461).** With `aplay`'s buffer at 200, 80 and 40 ms (the pen at 30 %, its clicks 80 to 140 counts) the same three takes give 452, 444 and 454: the time is the pen's own audio chain, not `aplay`'s. `tools/pen_sound_pipe.sh DIR [play] [aplay's words]` records the microphone in periods of 64 frames while `pengame` plays a click a beat with `latency=0`; `scripts/analyze_soundpipe.py DIR` compares. Its first run pushed the engine's directory for the engine and read a full-scale spike of the capture's own as a click; both are mended, and below about 60 % volume the clicks sit too near the room for it | the constant to within 20 ms ✓ (2.7 ms); 456 is the default `latency` |
| P3 | the tip as a key: on a RAM page without `textScanEnabled`, a tip press — does the scan page open, does event3 reach the engine | no page change and the press seen: the tip is the confirm key; else the menus stay on the two keys |
| P4 | a clap and a knock on the microphone beside a playing round (R7 of `octave.md`, never run) | nine of ten heard and at most two false in quiet: the clap mode; else it is dropped |
| P5 | each page rendered off screen by the pen's Qt, then used by a hand: keys, sound, the screen kept lit | a picture in `docs/evidence`, then the owner's word |

## 14. Who builds what, and where

| Branch (a worktree each, cut from `poteto/games`) | Files |
| --- | --- |
| `poteto/games-engine` | `pen-unified/pengame/`, `tests/test_pengame.py` |
| `poteto/games-rhythm` | `games_once.sh`, `GameKit.js`, `KeyMenu.qml`, the three rhythm pages, `scripts/bake_scores.py`, `pen-unified/games/{index.json,melodies,scores}`, `tests/test_games_once.py`, `tests/test_bake_scores.py`, `tests/test_game_pages.py` (its three pages), its one line in `pen_cmd.sh` |
| `poteto/games-voice` | the four pages of §9, `VoiceKit.js`, their helpers (`sums_once.sh`, `recite_once.sh`, the smallest read-only verb the word cards need in `dict_once.sh`), `scripts/bake_poems.py`, `pen-unified/games/{poems,idioms}.json`, the hub route they need if there is none, `tests/test_voice_plays.py`, their lines in `pen_cmd.sh` |
| `poteto/games` | this file, `docs/brief.md` §12, `CastleHome.qml` and its two titles, `pen_cmd.sh`, `pen-batches/games-1/`, the probes and the pictures |

An owner changes only its own files, besides its one line in `pen_cmd.sh`.
Nothing goes to the pen from a worker: the pen is driven from `poteto/games`
alone.
