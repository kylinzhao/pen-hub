# The music library (我的音乐): MP3 on the pen, played on the pen

The design, stated 2026-12-16. It began with the owner's two words of about
18:00, "开第五页，但是音乐播放放到第二页最后一个，其他的顺排" and "先做同 wifi 下
访问笔内网页上传，热点功能感觉不稳，其他窗口还没跑通", and was settled by six
questions put one at a time in the evening, each answered before the next was
asked (the owner's word: "一条一条问我"). Where each answer is written:

| # | The question | The owner's answer | Where |
| --- | --- | --- | --- |
| 1 | Where the card goes on the home | E: the fourth card of 说与听; 录音 moves to 记录与设置 | section 6 |
| 2 | How a child picks a track | one list, no groups | section 1 |
| 3 | Where the upload page is entered | in the recorder's page, as a second tab | section 5 |
| 4 | Who files an uploaded track | the server stores it, the hook files it | section 5 |
| 5 | A song silenced before its end | the place is kept; a tap goes on from it | section 4 |
| 6 | How the list is opened | five words on the bottom row: 歌单 顺序 单曲 随机 传歌 | section 7 |

## 0. What was read before this was written

All on the real pen on 2026-12-16 between 18:10 and 18:25, read-only, in RAM:

| Question | Answer |
| --- | --- |
| Can the pen decode MP3? | Yes. GStreamer 1.14.4 has `libgstmpg123`, `id3demux`, `audioconvert`, `audioresample`, `playback`; `mpg123audiodec` takes Layer 1 to 3, 8 to 48 kHz, one or two channels. A 3 s 44.1 kHz stereo MP3 made on the pen with `lame` came out as 529,968 bytes of S16LE (3.004 s, RMS 0.93), and as 96,178 bytes at 16 kHz mono. |
| What does decoding cost? | `mpg123` decodes a 3 s file in 38 ms; a `gst-launch` pipeline of the same takes 317 ms (its start-up). The pen had 11 MB of RAM free at the time. **The player is `mpg123`, not GStreamer.** |
| Can it start in the middle of a file? | Yes. `mpg123 -k 500` (about 13 s in) gave 460,800 bytes from 100 frames, the first 4 KB in 28 ms. |
| Does it tell where it is? | `mpg123 -C -v` prints a line a frame on stderr: `> 0000+1150  00:00.00+00:30.00 --- 100=100 128 kb/s`. Frame done, frames left, time done, time left, bitrate. So progress and length need no counting of bytes. |
| Are ID3 tags readable? | The file's head is an ID3v2 block (125 bytes here) with `TIT2`, `TPE1`, `TALB`, `TRCK`, `TLEN` frames. `strings` shows them; `mpg123`'s own tag print shows nothing, so a helper parses the block itself (section 3). |
| Room | `/userdata` had 498,578 KB free (4 % used); `/tmp` is a 488 MB tmpfs. At 128 kbps a minute of MP3 is 960 KB, so 400 MB holds about seven hours. |
| What is on the pen for moving bytes | `sqlite3`, `curl`, `wget`, `tftp`, `lame`, `sox`, `mpg123` 1.25.2, `flock`, `sha256sum`, busybox 1.27.2. BusyBox has **no** `httpd`, `nc` or `tftpd`. Port 80 is free on the pen's station side. |
| Who serves a web page today | `sharehttpd` (17,208 bytes, freestanding aarch64; the cable's limit is 49,152), started by `rec-share-on`, bound to the pen's Wi-Fi address under a token. It answers list, file, range and delete; its body is capped at 512 bytes and a request must be whole in five seconds. |
| The pen as a hotspot | Another session's branch `poteto/hotspot` has `hostapd` running from RAM at the time of this reading (pid 15577, `/tmp/pen-batch/hotspot-1/`). Nothing of it is on the pen's flash. Not this design's road. |
| Sound ownership | `stop_speech.sh` silences by `killall aplay`; our own helpers (ask, capture, translate, readaloud, voice, memo, voices) and the dispatcher call it or `radio_stop.sh` before they speak or record. A player that sounds through `aplay` is silenced by all of ours. The factory's pronunciation of a scanned word is the stock app's and is not in this repository: whether it ends `aplay` is unread. |
| The home | Four pages, 3/4/3/4 cards, all at their full width and height; `tests/test_unified.py` holds the counts. |

Two facts no probe settled, and the design says so where they matter: whether
a GStreamer-free `mpg123 | aplay` chain is clean at 44.1 kHz on the speaker
(it decoded to a file; nobody has listened), and how long `sharehttpd` takes
to grow by an upload.

## 1. The owner's two words, and what follows

1. **The entry.** Settled in section 6: the player is the fourth card of 说与听
   and 录音 moves to 记录与设置.
2. **The road in.** The same web page and the same small API as the recorder,
   over the pen's own Wi-Fi connection: a phone or a computer on the home
   Wi-Fi opens what the pen shows. The hotspot is another session's work and
   stays out of this one.

**Choosing a track: one list** (the owner's pick, 2026-12-16, about 19:10,
asked one question at a time). There are no groups, albums or folders on the
pen or in the index: one list, one track a row, in the order the tracks were
added, and the modes list / one / shuffle walk that one list. So
`library.tsv` has no group column, and no page for groups is built. With
many tracks (thirty or more) the list is long to scroll; that was said to the
owner and the one list was taken.

## 2. Two things with one edge between them

This is not one feature. It is two, and the edge between them is one line in
a table:

- **The library and the player** live on the pen and know nothing of where a
   file came from.
- **The road in** takes a file from a browser and hands it to the library
   through one verb, `lib-add`. Today only the web page calls it; the cable
   bridge and a bulk tool can call the same verb later without the library
   knowing they exist.

So a page can be built and tested with files put on the pen by tftp, and the
upload can be built and tested against a library that already works.

## 3. Where things live

On the pen, under `/mnt/sdcard/vibewand/`, beside `recordings/` (语音速记's
marks stay in `/userdata/vibewand/memos/`) and never inside either (the
recorder's `adopt` walks `recordings/*.mp3` and would
take a song for a recording). The folder was `/userdata/vibewand/music`
until batch `storage-1` on 2026-12-17 moved the recordings and the library to
the pen's 2.9 GB partition (`research/recorder.md` section 2 has the
partitions and the owner's word); the old name stayed as a link:

```
/mnt/sdcard/vibewand/music/
    library.tsv          the index: one line a track, oldest first
    <id>.mp3             the file, named by its id
    incoming/            a file on its way in lives here under a temp name,
                         and is renamed into place when whole
    prefs.json           {"mode":"list","pos":{"<id>":<frames>,...}}: the mode,
                         and where each silenced track stopped
```

And in the pen's RAM, the way every play keeps its state
(`/tmp/vibewand-pen-cmd/`):

```
player-state.json       what plays now, written whole (tmp then mv)
player-<role>.pid       decoder, player
player.log              the decoder's stderr, read for the position
```

The line of `library.tsv` is tab-separated, in the manner of the recorder's
`index.tsv`:

```
<id> \t <file> \t <title> \t <artist> \t <dur> \t <bytes> \t <added>
```

- `id` is `m<YYYYmmdd>T<HHMMSS>`: the recorder's shape with an `m`, so one
  `awk` tells a track from a recording anywhere both names appear.
- `title`, `artist`: from ID3 (`TIT2`, `TPE1`), UTF-8, tabs and newlines
  changed to spaces; when the file has no tag the title is the name of the
  file **on the phone**, as the page sent it (`X-Filename`), without the
  extension and at most 200 bytes, and the artist is empty. A file that
  reaches `lib-add` without a name from a page (a tool over the cable) is
  named after its part, as before. The owner's pick of 2026-12-18, after a
  song came out as `cb0ym81i`.
- `dur` in seconds, from `TLEN` when present, else from the first frame count
  `mpg123 -t` prints.
- The file is only ever reached through the name in this table, never through
  a name from a request: the rule of `sharehttpd`.

An id is given out under `flock` on `music/.lock`, and the table is replaced
whole through `.tmp` and `mv`, as the recorder's is. A `.mp3` in the folder
with no line (the pen died between the rename and the line) gets one the next
time the helper runs, from the file itself, the way the recorder adopts.

**ID3 in shell.** The block is `ID3`, two version bytes, one flags byte, four
syncsafe bytes of size; then frames of four letters, four bytes of size, two
of flags, and the text. A text frame is one byte of encoding (0 Latin-1,
1 UTF-16 with BOM, 2 UTF-16BE, 3 UTF-8) and the text. The helper reads the
first ten bytes with `od`, then the size, then walks the block with `dd` and
`od`, frame by frame, until `TIT2` and `TPE1` are found or the block ends.
Encoding 3 (UTF-8) is taken as it is. **The pen has no `iconv`** (read on
2026-12-16: neither a binary nor a busybox applet), so 0, 1 and 2 go through
`sqlite3`, the one text converter on the pen, and this is measured, not
guessed: the bytes become code points (`hex_to_cp`: two bytes a unit for
UTF-16, the BOM read to tell LE from BE, a surrogate pair made one point,
one byte a point for Latin-1) and `select char(<points>)` gives the UTF-8
text. Read right on the pen on 2026-12-16 with a UTF-16 tag: 小星星 / 王雨然;
on the Mac with UTF-8, UTF-16 and Latin-1 (Frère Jacques) under sh and dash.
A tag the helper cannot read gives the file's name on the phone, which is
what a track with no tag gets anyway.

**Two facts of the pen's tools, each found by a probe on 2026-12-16.** The
pen's awk is busybox's, and it reads `out (x)` as a call of a function `out`
(“Call to undefined function”), where the Mac's awk joins the two: so in an
awk program a name is never followed directly by a bracket unless it is a
call, and `tests/test_library.py` holds the two scripts to that. And `od`
on a Mac ends with an offset line that busybox's omits: a number is read
from the first line only, which is right on both.

In the repository, where each play's parts stand:

```
pen-unified/
    lib_once.sh           the library and the player behind pen_cmd.sh
    lib_play.sh           the process left behind: mpg123 | aplay, the position
    lib_stop.sh           ends the player and prints nothing, for the dispatcher
                          before a recording, as radio_stop.sh is for the radio
    LibraryPage.qml       我的音乐: what plays, the modes, the road in
    TrackListPage.qml     歌单: the list
    ShareQrPanel.qml      reused as it is for the address
    pen_cmd.sh            one line: lib-*) exec "$UNIFIED/lib_once.sh" "$verb" ;;
src/pen_hub/share/
    index.html            the page, with its 录音 and 音乐 tabs; under 音乐 the
                          选择文件 button, a progress line, and the library
pen-ui/assets/home/
    sig-library.png       the medallion, drawn by scripts/build_home_art.py
pen-batches/music-2/     the narrow batch: this feature's files and the three shared
docs/research/music.md   this file
```

## 4. The helper: `lib_once.sh <verb>`

The body of a request, when the hook saved one, is in `$WORK/<verb>.in`; an
argument on the command line comes first. Every answer is one line of JSON of
at most 8 KB. A verb that starts sound returns at once; what plays reports
through `player-state.json`.

| Verb | Answer |
| --- | --- |
| `lib-list [first]` | `{"ok":true,"count":N,"free":bytes,"total_bytes":bytes,"mode":"list","tracks":[{"id","title","artist","dur","bytes","n":<1-based place>}]}` (`free` is the room on the library's partition in **bytes**, the unit of the page's `size()` and of the recorder's list; until 2026-12-18 the helper sent the kilobytes of `df -k` and the page read 2,998,105 of them as 2.9 MB): `first` is the place of the first track wanted (1 when absent), at most 20 a page. **The list is always in the order the tracks were added, whatever the mode**: the mode decides only what 下一首 plays (the next added, the same again, or another by chance), never the order of the list, so the list is a place a child can find a song again in. The hook answers at most 8 KB, and a track's two names can be long, so a page is twenty. |
| `lib-state` | `{"ok":true,"phase":"idle\|playing\|paused\|stopped\|failed","id","pos":<frames>,"total":<frames>,"bitrate":<kbps>,"since":<unix>,"err":""}` from the state file; `stopped` is a track silenced before its end, with its place kept (a tap goes on), `idle` no track or one that ended; `pos` and `total` come from the decoder's own line, so a VBR file is right too. |
| `lib-play <id> [pos]` | what played is stopped, this one starts from frame `pos`; without a `pos` from the place the track was last silenced at (`prefs.json`), which is 0 for a track never silenced or stopped by hand. The answer is `{"ok":true,"id","phase":"playing"}`. The same track already on is `{"ok":true,"id","changed":false}` and is left alone. `no_such_track`, `bad_id`, `cannot_play` (the decoder ended at once). |
| `lib-pause`, `lib-resume` | the decoder and the player are stopped and continued by signal, the phase in the file follows; `not_playing`, `not_paused`. |
| `lib-stop` | both are ended and the place is forgotten: the next `lib-play` of this track starts at its head. `{"ok":true,"phase":"idle"}`. (A stop by the child is a stop; a stop by another sound keeps the place, section 4.) |
| `lib-seek <±seconds>` | the track is restarted at `pos` plus or minus the frames the seconds are at this file's rate, as a pause and resume are (the decoder is cheap: 28 ms to the first bytes). |
| `lib-step <±1>` | the track before or after this one in the mode's order, started. |
| `lib-mode <list\|one\|shuffle>` | `{"ok":true,"mode"}`; saved in `prefs.json`. `one` repeats the track; `shuffle` picks another than this one. |
| `lib-add <name>[\t<file's name on the phone>]` | the only way a file enters the library (the share server asks the hook for it after an upload). `name` is a file in `music/incoming/` that `api/upload` wrote and renamed to `<name>.mp3`; after a tab may come the name of the file on the phone, which is the title of a song with no tag (section 3); the helper checks the file (section 5), gives it its id, moves it into place, writes its line, and answers `{"ok":true,"id","title","artist","dur"}` or `{"ok":false,"error":"not_mp3\|no_room\|cannot_write"}`, in which case the file goes. The server calls it over the loopback at the end of an upload (section 5); a bulk tool over the cable can call the same verb later. |
| `lib-delete <id>` | removes the line, the file and the track's remembered position; a track that plays is refused with `playing`. |
| `lib-share-on`, `lib-share-off` | the same `sharehttpd` the recorder starts, with both folders, so one address carries the 录音 and 音乐 tabs (section 5). Started by the recorder's own `rec-share-on` when the library's folder is there; these two verbs are the music page's way to ask for it and to end it, and answer the same `share` object: `{"ok":true,"share":{"on":true,"url":"http://<ip>/<token>/#music"}}` with the page opened on its music tab; `no_wifi`, `no_server` as the recorder's do. A server already up is left as it is and its address is answered. |

**One sound.** The pen has one speaker, and our own helpers silence it with
`killall aplay` (`stop_speech.sh`). So:

- The player sounds through `aplay`, and every one of ours silences it with
  no change to them: AI 聊天, 识图朗读, 对话翻译, 朗读, 语音速记, the voices'
  preview and the rest. **Whether the factory's own pronunciation of a
  scanned word also ends it is not read**: that sound is the stock app's,
  not in this repository, and no probe has played a song through a scan
  yet (section 9). The dictionary comes first either way, as the product
  rule says.
- **An interrupted song: the position is kept, and a tap goes on from it**
  (the owner's pick, 2026-12-16, about 19:40, asked one question at a time;
  not taken: start the track again from its head, or go on by itself when
  the page comes back). The process left behind (`lib_play.sh`) notices its
  `aplay` is gone, writes `phase: "stopped"` with the position into the
  state file and the position into `prefs.json` for that track. The page
  that comes back shows `停了 00:42 / 01:30` (section 7); `lib-play` without
  a `pos` starts from the remembered place, and the head is reached by 快退
  held, or by the track's end clearing the place. Nothing goes on by itself
  when the page opens: a song that starts unasked after the child went to
  record something would startle, and the dictionary keeps its place.

- `lib-play` is what `radio-start` is: it stops the radio first
  (`radio_stop.sh`) and the other way round is done by the dispatcher's
  `sleep 0.3` after a stop, as for `voice-start`.
- The microphone and the speaker do not overlap by design (RK817, the plays'
  contract): a recording starts only after the player has let go. So
  `voice-start`, `tr-start` and `rec-start` in `pen_cmd.sh` call a new
  `lib_stop.sh` beside `radio_stop.sh`. **This is a departure from the first
  draft of this section, which had `rec-start` refuse with `playing`:** a
  stop is what the radio gets in the same line and what a child expects of
  the key (the song ends, the recording begins), where a refusal would be a
  message to read. A stop from here is a stop by hand: the place is
  forgotten.

**The chain.** `mpg123 -q -s -v [-k <frame>] <file> | aplay -q -D default -t
raw -f S16_LE -r <rate> -c <channels>`, left behind as the recorder leaves its
`arecord | lame`: both ends ignore the hangup and write their pid on the way
in. The rate and the channel count are read from the file's first frame at
`lib-play` (`mpg123 -t`, about 30 ms) and not kept anywhere: nothing to keep
in step with the file. The decoder's stderr is its progress line a frame
(`-v`: `> 0136+1014  00:03.14+00:23.48 --- 100=100 128 kb/s`); the process
left behind (`lib_play.sh`) reads the last one once a second and writes
`player-state.json` whole, so no page reads the log and nothing else polls
the decoder. Its numbers are padded (`0136`), and sh reads a leading zero as
octal: the padding is cut before any arithmetic.

**Pause holds the decoder alone.** The first draft stopped `aplay` too; on
the pen (2026-12-16) a chain stopped and continued that way underran
(“underrun!!! (at least 1098.938 ms long)”). So `lib-pause` sends SIGSTOP to
the decoder only: `aplay` plays what it holds (under half a second) and then
waits on the pipe, and `lib-resume` sends SIGCONT. Read on the pen and on the
Mac: no sound during the hold, and the sound goes on after it.

**A track that ended is told from one that was silenced** by the frames the
decoder says are left: none, and it ran to its end (`idle`, the place
forgotten); some, and `aplay` was ended by somebody else (`stopped`, the
place kept). A decoder that ends before its first line is `failed`.

## 5. The road in: the same server, one more verb

**One page, two tabs** (the owner's pick, 2026-12-16, about 19:20, asked one
question at a time). The recorder's transfer already does half of what was
asked: the pen runs `sharehttpd` on its Wi-Fi address, a browser opens the
address the page shows, and lists, plays, downloads and deletes. The music
goes into **that same address and that same page**, as a second tab beside
录音: the page gets `录音 | 音乐`, and under 音乐 the upload and the library.
A page of its own for the music (the other choice put) was not taken.

**What the pick costs, said before it was taken and written here so it is not
rediscovered:** the recorder's page changes (a second tab), and `sharehttpd`
learns the music paths. The recorder's paths, their tests and their table do
not change: see the next paragraph for how the server was kept from learning a
second table.

**The server knows no track (as built, 2026-12-16 night).** The first draft of
this section had `sharehttpd` read two tables, one struct with two instances.
Reading the source to build it showed the server bound to the recorder's
shapes in thirteen functions: `parse_row` wants five columns (a track has
seven), `send_list` writes the recorder's JSON, `recording_now` reads
`rec.id` and `rec.pid`, `is_id` and the lock are the recorder's. A second
table would have forked every one of them, and written the library's rules a
second time in freestanding C, which is the shape the owner did not take
(decision 4). **So the server carries bytes and nothing else**: under
`<token>/music/` it writes an upload to disk, sends a file, and hands every
question about tracks to the hook, which runs `lib_once.sh`. The owner was
asked which of the two shapes to build and did not answer that night; this is
the one that follows decision 4, and the other can be added on top of it
(a table-reading `music/api/list`) without undoing it. **The recorder's paths
stay where they are** (`api/list`, `api/file/`, `api/delete`): the draft's
move of them under `/rec/` was not needed, for the page is ours and the
asymmetry lives inside it alone.

The paths, as `tests/test_share_music.py` holds them:

| Under `<token>/music/` | What the server does |
| --- | --- |
| `POST api/upload` | The body is the whole file (`Content-Type: audio/mpeg`, not multipart: the page sends the `File` through `XMLHttpRequest` for its progress). It is written as it comes to `<music>/incoming/<name>.part`, `name` eight marks of `a-z0-9` from `/dev/urandom`; capped at 32 MB and at the room (20 MB must stay), both answered from `Content-Length` before a byte is read. When the length is in, the part is renamed `<name>.mp3` and the hook is asked `lib-add` with the name as the body, and after a tab the file's name on the phone when the request carried it as `X-Filename` (percent-encoded, as `encodeURIComponent` writes it, `+` for a space); what it answered is the answer. A body that stops, or thirty seconds without a byte, loses its part and asks nobody. |
| `GET api/list`, `GET api/state` | `ask_hook("lib-list")`, `ask_hook("lib-state")`, answered as they are. A query is dropped before the hook. |
| `POST api/delete` | The body `id=<id>` (512 bytes at most, read after the routes as the recorder's is); the bare id goes to the hook as `lib-delete`. |
| `GET`/`HEAD api/file/<id>[?dl=1]` | `<music>/<id>.mp3` sent whole or as `Range` asks, named for a download with `?dl=1`. The server looks no line up: the file is the id's. |
| anything else | 404. |

**How the server finds the library and the hook.** Both from the environment,
as `WORK` already did; the command line is as it was, so the recorder's tests
and its stubs stand. `MUSIC_DIR` is the library's folder: without it every
`music/` path is 404 and the server is the recorder's alone. `HOOK_PORT` is
the hook's port, 18791 by default; the tests on a Mac name another. The
recorder's `rec-share-on` gives `MUSIC_DIR` when the library's folder exists
(`MUSIC_LIB`, `/mnt/sdcard/vibewand/music`), and nothing when it does not.

**`ask_hook`** is the server's one request as a client: `connect` to
`127.0.0.1:<port>`, `POST /<verb>` with the body, the answer's head read for
`Content-Length`, the body kept in `g_hook`. **A body handed to it must not
point into `g_hook`**, which is where the request is built (found on the Mac:
the request line came back as the body). The hook answers in under a second
on the pen; `HOOK_MS` (10 s) is the ceiling, and after it the answer is
`no_hook`.

**Two facts of the pen found the night this was built.**
- **`s_timeout` fails on the pen.** `setsockopt(SO_RCVTIMEO)` through the
  program's own `sc(105, …)` returns −8 on the pen while `connect` stands
  (`ask_hook: connect 0+ timeout 8-`, read from a diagnostic build), and the
  recorder's `answer()` has called it unchecked since it was written, so the
  server has run with no socket timeout and its polls and stall clocks for
  its brace. `ask_hook` now asks only the connect's answer and keeps its own
  clock. **What the −8 is is not read**: 8 is `ENOEXEC` in the generic table,
  which `setsockopt` does not return; whether the syscall's sixth argument
  reaches the kernel on this path is the next thing to look at. It is not
  this feature's to fix, and it is written here so that whoever touches
  `s_timeout` next starts from it.
- **The hook leaves a file for every request it gets** (`<work>/<verb>.in`):
  that is how a request that reached it is told from one that did not.

**Who hands the part to the library: the server calls the hook** (the
owner's pick, 2026-12-16, about 19:30, asked one question at a time). The
browser page runs on the phone and cannot reach the pen's loopback
(`127.0.0.1:18791`, where the hook and the helpers answer), and `sharehttpd`
runs no program today (read in the source on 2026-12-16: its `do_delete`
rewrites `index.tsv` itself under `flock`, with no shell; the binary is
freestanding and has no `exec`). So at the end of `api/upload` the server
makes one connection of its own to the hook, sends `POST /lib-add` with the
part's name as the body, and after a tab the name of the file on the phone
when the page sent it as `X-Filename` (percent-decoded by the server; the
helper names a song with no tag after it), waits for the answer, and gives
the page what the hook answered. **There is no `lib-commit`**: the draft's second name for
`lib-add` was one concept more than the thing needs.

- The library's rules live in the helper alone, in shell, where they can be
  tested as every helper is (`tests/test_library.py`); the server gained one
  client function (`ask_hook`), and is 24,872 bytes of the cable's 49,152.
- The hook runs inside the stock app, so a song goes in only while the app is
  up. The page is what starts the server, so the two are up together as a
  rule; but the server is a process of its own and outlives the app (it
  ends by its idle rule, fifteen quiet minutes), so a phone that uploads
  while the app has been restarted, and the hook with it, meets no hook.
  Then the part is answered `{"ok":false,"error":"no_hook","part":"<name>"}`,
  the page says 笔上的程序没有在运行。回到“我的音乐”页，它会自己出现, and the
  whole file stays in `incoming/` for the next `lib-list`, which adopts a
  whole part as the recorder adopts a recording.
- The other shape, the server filing the track itself in C as `do_delete`
  unfiles a recording, was not taken: it would write the rules twice and
  need the ID3 parse, UTF-16 to UTF-8 included, in C with no `iconv` to lean
  on.
## 6. Where the card goes: as built

The owner's word (2026-12-16, about 18:00): "开第五页，但是音乐播放放到第二页
最后一个，其他的顺排." Five cards fit no page under the rule of 2026-12-15, so four
readings that could be drawn were put to the owner one at a time, and **E** was
taken: the player the fourth card of 说与听, 录音 to move on.

The home changed under it twice before the card was drawn: 朗读 left (2026-12-17
morning, 说与听 three tall cards), then 听写 came and the home was laid out again
on the owner's word “首页 3 个，查词典、AI 聊天、录音。其他页面都是 4 个卡片” (常用 =
查词典, AI 聊天, 录音; 记录与设置 = 生词本, 听写, 历史记录, 设置). With 录音 on 常用
and 记录与设置 full, "录音 moves on" had no page to move to; and 说与听 at three
tall cards had room for a fourth only by becoming four wide ones. **So as built
(batch `music-3`, 2026-12-17 22:07): 说与听 is four wide cards, 对话翻译, 语音速记，
识图朗读 and 我的音乐, the music last** — the owner's "最后一个" kept, nothing moved,
and "其他页面都是 4 个卡片" met. Fifteen cards, [3, 4, 4, 4].

## 7. What the pages show

A player page and the list under it, in the gilded look of the others (midnight
blue, gold, cream, the serif for names), words 14 or more, everything
tappable 44 high.

**The card:** 我的音乐 on 说与听 (section 6), a wide card 148×58 at x 160,
y 88 where 录音 was, with a medallion of a lyre (`sig-library.png`). 录音
takes the first place of 记录与设置.

**我的音乐 (`LibraryPage.qml`), 320×170:**

```
┌──────────────────────────────────────────┐
│ ‹返回      我的音乐            12:30  87%│  header, y 0 to 28
│  ‹        小星星 · 王雨然          ›    │  y 24 to 68: the track before, the title, the track after
│  ▶     ■      ◁◁          ▷▷            │  the controls, y 68 to 112, 44 high
│  ▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▭▭▭▭▭   00:42 / 01:30  │  the bar, y 114 to 120, and the time at its right, 12 px
│  歌单   顺序   单曲   随机    传歌     │  y 126 to 170: five words, 44 high
└──────────────────────────────────────────┘
```

- The sketch is the layout, and the hit boxes a test will hold it to are
  these (x, y, width, height on the 320×170 page). Every thing a child taps
  is 44 high or more, as the rule says, though its mark is smaller: the
  strip it sits in is what takes the tap.
  - header, y 0 to 28: 返回 (0, 0, 56, 44); the clock and the battery to
    the right.
  - the title row, y 24 to 68: `‹` (0, 24, 44, 44) is the track before and
    `›` (276, 24, 44, 44) the track after; the title and artist between
    them, x 48 to 272, 17 px, elided; `01 / 12`, the track's place, under
    the artist at the right, 12 px.
  - the controls, y 68 to 112 (44 high): 播放/暂停 (28, 68, 64, 44, the big
    one, gold when it starts something), 停止 (108, 68, 44, 44), 快退 10 秒
    (172, 68, 44, 44), 快进 10 秒 (248, 68, 44, 44).
  - the bar and the time, y 114 to 122: the bar x 8 to 196, the track's
    place in it; the time x 204 to 312, 12 px, `00:42 / 01:30`, or `停了
    00:42 / 01:30` for a song that was silenced. Neither is a thing to tap:
    a finger is too wide for 320 pixels to be a place in a song. A notice
    (没有连上 Wi‑Fi, 播不了这首歌) takes the time's place for three seconds,
    as the radio's note is.
  - the bottom row, y 126 to 170 (44 high), five words 58 wide, 3 apart,
    14 px: **歌单 (8, 126, 58, 44)** opens the list (the owner's pick,
    2026-12-16, about 19:50, asked one at a time: five words on the bottom
    row; not taken: a tap on the title, or a long press on `›`); 顺序 (69,
    126, 58, 44), 单曲 (130, 126, 58, 44) and 随机 (191, 126, 58, 44) are
    the three modes, the one that is on in gold; 传歌 (252, 126, 58, 44)
    is the road in. 传歌到笔 is four characters, about 56 px at 14, which
    is the whole 58: the word on the pen is 传歌.
- What plays is read from `player-state.json` once a second while the page
  shows, and the position from the decoder's line; the bar moves once a
  second, no faster (nothing of the GPU is asked for at rest).
- 传歌 turns `sharehttpd` on (the same server the recorder starts, with
  both folders) and shows the address in the `ShareQrPanel` the recorder
  uses; the address is `http://<ip>/<token>/#music` and the panel's QR is
  scanned by the phone, which opens the page on its 音乐 tab. **This is the
  owner's road in:** the pen is on the home Wi-Fi, the phone is on the home
  Wi-Fi, the page opens.
- With no track: 还没有歌。连上家里的 Wi-Fi，点传歌，用手机把歌传进来。 No
  track: the controls are drawn dim.

**The list (`TrackListPage.qml`):** opened by 歌单 on the bottom row (the
owner's pick, section 7's hit boxes). One track a row, 44 high, the title
14 px, the artist 12, the place number in the digits font; the row of the
track that plays is in gold. Volume keys step the highlight, a tap plays,
返回 goes back to the player. A long press on a row (a second) asks
删掉这首歌吗 with two wide words 删掉 / 不删.

**The doze:** two minutes without a touch, as the radio: the clock and the
title large, the sound goes on.

## 8. What has to change in what stands

- `CastleHome.qml`: the rows of `tiles` as section 6 says (我的音乐 takes
  录音's place on 说与听; 记录与设置 becomes four wide cards with 录音
  first); `pageCount` stays 4. The art: a card is named by a medallion
  (`sig-<key>.png`) and a page by a picture (`title-<page>.png`), both drawn
  by `scripts/build_home_art.py`; the one new picture is `sig-library.png`,
  and the batch carries it under `/userdata/vibewand/assets/home/`. The four
  page titles stay: each still names what is on its page.
- `pen_cmd.sh`: `lib-*` line in alphabetical order; `lib_stop.sh` beside
  `radio_stop.sh` in the `voice-start` and `tr-start` lines; a refusal for
  `rec-start` while a track plays.
- `stop_speech.sh`: nothing. It already ends `aplay`.
- `src/pen_hub/share/index.html`: the 录音 and 音乐 tabs; under 音乐 the
  upload, its progress, and the library.
- `share_httpd.c`: the 音乐 paths under `<token>/music/` (section 5): the
  upload's body streamed to `incoming/`, a track's file with `Range`, and
  every question about tracks handed to the hook by `ask_hook`. The
  recorder's paths are as they were. `MUSIC_DIR` and `HOOK_PORT` come from
  the environment. Built by `pen-unified/share_build.sh`: 24,872 bytes of
  the cable's 49,152, and `tests/test_share_httpd.py` holds the committed
  binary to the committed source.
- `recorder_once.sh`: `rec-share-on` gives the server `MUSIC_DIR` when the
  library's folder is there (`MUSIC_LIB`), and nothing when it is not;
  nothing else in it changes. Its stub in `tests/test_recorder.py` writes the
  environment it was given, and one test reads it.
- `tests/test_unified.py`: the counts become `[3, 4, 4, 4]` and its Node
  script's taps move with the cards (录音 is on page 3 now); the count of
  fourteen and `pageCount: 4` stay. **This file states a requirement; the
  rule of the repository says it is not edited to make a test pass, and the
  owner's word of 2026-12-16 is the change of the requirement. So it is
  changed with the owner's word quoted.**
- `tests/test_share_httpd.py` and `tests/test_share_api.py`: the rows for
  the second folder and the upload, and whatever of the 59 that pin the
  page's paths changes with them. `docs/research/recorder.md` §4 gains the
  rows and says the recorder's paths moved under `/rec/`.
- A new `tests/test_library.py` for the helper, in the manner of
  `tests/test_radio.py`: tools from the environment (`MPG`, `APLAY`, `WORK`,
  `LIB_DIR`), the table's lock, the adopt, the modes, the delete.
- The batches: `pen-batches/music-2/make.sh` as a narrow batch (the
  feature's files and the three shared: `CastleHome.qml`, `pen_cmd.sh`,
  `sharehttpd`); `unified-1`, `music-1`, `recorder-1` refilled by their
  `make.sh`.

## 9. What only the real pen can tell, and the order

**Done on the pen on 2026-12-16, 20:45 to 20:55, in RAM, with the pen's own
mpg123, aplay, sqlite3, flock and busybox ash** (nothing under `/userdata`,
the stage under `/tmp` removed after): the four scripts parse under ash; a
UTF-16 tag reads to 小星星 / 王雨然 through `sqlite3 char()`; add, list, delete
and the refusals answer as on the Mac; a 30 s track played by the pen's aplay
walks at the pace of sound (128 frames at 3 s); `killall aplay` at 3 s leaves
`stopped` at frame 144 with the place in `prefs.json`, and the next `lib-play`
goes on from 144; pause holds and resume goes on; seek and step answer;
nothing of the chain is left after `lib-stop`. What the pen taught that the
Mac could not is in section 3 and section 4 (busybox awk, `od`, the pause).

**Done for step 2 on the pen on 2026-12-16, about 23:30, in RAM, with the real
hook.** The aarch64 `sharehttpd` (24,872 bytes) runs under the pen's busybox
with `MUSIC_DIR` on a folder in `/tmp`; a 300 KB body posted with the pen's
`curl` lands whole in `incoming/` under its eight-mark name and is renamed
`.mp3`; the recorder's `api/list` answers as before; and `ask_hook` reaches
the real hook on 18791 and brings its answer back, which that night was
`{"ok":false,"error":"unknown_verb"}`: the flash's `pen_cmd.sh` has no `lib-*`
line until the batch goes on, and the hook's answer to a direct request was
the same. **Not reached from this Mac:** the pen was on another Wi-Fi
(192.168.118.x), so the round went over the loopback, not the air, and the
page was not opened from a phone. The last hop of the road in, the real hook
running the real `lib_once.sh` on the pen, waits for the batch.

Still open, in this order:

1. **Listen.** The chain `mpg123 -s | aplay -r 44100 -c 2` on the speaker at a
   volume a person sets (the pen was at 0 all evening). Clean, at the right
   pitch, no clicks between tracks: go. A wrong pitch or a stutter: the chain
   resamples to 16 kHz mono through `sox` on the way (`mpg123 -s | sox -t raw
   ... -r 16000 -c 1 -t raw - | aplay`), and `audio.cfg` stays.
2. **A song ended by the pen's own sounds, through the hook.** A word
   scanned on the factory's page while a song plays: read whether the
   factory's pronunciation ends `aplay` at all (it is the stock app's sound,
   not ours, and no probe has looked). If it does not, the song plays under
   the word, which may be wanted or not: the owner hears it and says. Then
   one of our own helpers (AI 聊天) through the hook: the page reads `停了
   00:42 / 01:30`, a tap goes on from 0:42.
3. **A UTF-16BE tag and a tag with a cover picture** (`APIC`, a frame the
   reader steps over): both read on the Mac, neither on the pen.
4. **The upload from a phone, after the batch.** The real hook running the
   real `lib_once.sh`: a 5 MB file, the time it takes, the title read, the
   row on the page; a 30 MB file: the room and the stall rule; an upload
   while the stock app is down: `no_hook`, and the part adopted at the next
   `lib-list`. On the Mac the page was driven in headless Chrome against the
   real server and a stand-in hook (`tests/fake_hook.py`): the tab, an
   upload with its progress, the library, `#music`.
5. **`s_timeout`'s −8 on the pen** (section 5): what it is, and whether the
   recorder's server has a timeout at all. `lib_once.sh` is 31 KB of the
   cable's 49 by itself: what is added to it from here is watched.
6. **A finger.** Every hit box of both pages (section 7) in a test, a
   picture from the pen's own Qt (`tools/ui_preview`), and the owner's tap.
