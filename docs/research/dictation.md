# Dictation (听写): the pen reads a word on a timer, the child writes the English

The design of 2026-12-16 night, revised after its review. It began with the
owner's word at about 20:30, "我觉得可以来一个生词听写功能，并且支持导入词书，可以对生词
或者指定的词书进行听写", with the using-git-worktrees skill named and "充分设计一下，跟我讨论方案，
之后再开始开发", was settled question by question until "开干，拉 worktree，你先做设计，做完了
用 @reviewer 做好 review 再开工" at about 21:20. The first draft went to the
`reviewer` agent at 21:50; it found 3 blockers, 12 major and 2 minor findings,
and section 15 says what became of each. Nothing is built and nothing is on
the pen.

- Worktree `.worktrees/pen-hub-dictation`, branch `poteto/dictation`, cut from
  the trunk `b39bc1c`. Baseline there: 1158 passed in 9:29, nothing failed.
- Every fact in section 0 was read first-hand that night, from the pen over USB
  adb (read-only; five probe scripts lived in its RAM under `/tmp` and were
  removed), from the trunk, and from the factory QML carved into a scratch
  directory by `scripts/extract_official.py`.
- Where 听写 is opened was the owner's word (section 8): a card on the home,
  beside 生词本, in a home laid out again as the owner asked on 2026-12-17.

Where each of the owner's answers is written:

| # | The question | The owner's answer | Where |
| --- | --- | --- | --- |
| 1 | How an answer is judged | 纸上写、自己点对错 | section 2.4 |
| 2 | Which language is written | 只听写英文单词 | section 2 |
| 3 | What is dictated | the looked-up words and word books imported in the backend, with a name and a box for the words, turned into Chinese and English by the system | sections 2.1, 4.2 |
| 4 | The scope of the looked-up words | 当天, 三天, 七天, 随机 50 次, 随机 100 次 (50 and 100 words, by the owner's word on my reading) | section 2.2 |
| 5 | What the pen reads | the Chinese or the English, by a choice; the child writes English either way | section 2.3 |
| 6 | The pace | 贴近课堂，允许设置间隔: the pen reads on a timer to the end of the list, the child marks every word afterwards; the interval is set | sections 2.4, 6.2 |
| 7 | Four holes I found in the design, and two things other products do (a check page before a list is saved; wrong words kept to practise first) | 你判断都对; 你说的都对 | sections 1c, 4.2, 2.5 |

One more choice is mine, said so here: a word book is dictated whole, in its
order (section 2.2).

## 0. What was read before this was written

### 0.1 How a word is pronounced on this pen

- The factory's word page speaks through `ttsManager.play(word, "en-US")`
  (`001a2af8.qml:208`; it reads `ttsManager.playContent`, `isInSynthesis`,
  `isPlaying`). Our pages live in the same engine and already call it:
  `CapturePage.qml:37` and `:68` call `ttsManager.stop()`.
- `/oem/bin/sgxserver_tts.sh` starts `sgxserver` with two TTS instances,
  `zh-cmn-Hans-CN` and `en-US` (`/oem/tts/lib/libsgtts.so`, a config each under
  `/oem/tts/conf/`), on the socket `/tmp/sgxserver.socket.tts`. That process
  runs from boot (pid 780 at 20:30).
- `speak_once.sh "<text>" [lang]`: the plan's voice when `cloud.env` has the key
  and the service answers (`curl -m 180`, one pid file and scratch files shared
  by every caller), else the pen's own voice, which speaks Chinese only. It is
  made for long answers, not for a word every ten seconds.
- `stop_speech.sh` is what silences the pen: `killall aplay`, then the curl of
  the plan's TTS, every `--tts-test` and every `speak_once.sh`.
- `/audiodata` holds the factory dictionary's word audio, 29,823 files
  `<word>_usa.mp3` but 35 `_uk`, 192 kbps 44.1 kHz, lowercase single words
  only. 听写 does not use it.

### 0.2 The factory dictionary, `/aidata/dictionary/dict.db`

380 MB of SQLite 3, opened with `file:…?mode=ro` (the pen's `sqlite3` has no
`-readonly`). `en_zh_dict(ID, text, content)` with 188,102 rows and `zh_en_dict`
with 580,616, each with an index on `text`. A lookup by `text` takes under a
second; a whole-table scan took 3 to 5 s with the stock app running.

- An English `content` is a JSON array. Under `$[0]`: `word`,
  `first_interpretation` (one short meaning, "象" for `elephant`, and empty for
  `living room`, `ice cream`, `windy`), `usual[].values[]` with `pos`,
  `keyword_score`, `phonetic[]`, `exchange_info`, `levelList` (eight exam tags
  and no school grade), `bilingual_example[]`.
- **It is cased**: `English` and `Monday` are in it, `english` and `monday` are
  not; 8,892 entries begin with a capital, 69,897 contain a space. And the
  lower-cased headwords are not unique: 188,102 heads fold to 186,824 forms,
  1,274 of them shared (`ABA` and `aba`, `Abo` and `abo`). **Measured at
  22:35**: one scan of the whole table by `lower(text)`, joined to 500 asked
  words and with the meaning read, takes a second; a table of the folds takes a
  second to build and four to load again. And `first_interpretation` is empty
  in about one entry of two (255 of 481 in the sample), so the first sense is
  the second place to look, not a corner. So a word is matched by one scan a
  sync, and the headword shown is spelled as the text came in when there is
  such a head, else the all-lower-case one, else the first.
- The pen's font lacks the glyphs of a phonetic transcription (`records.py`,
  `_pen_detail`), so no phonetic is drawn on a page.

### 0.3 Where a 生词 is, and what else is in that list

- The hub's word book is every lookup whose kind is `word`:
  `Word(id, text, detail, first_seen, last_seen, times)`, keyed by
  `text.casefold()` (`records.py`, `_word_book`). `GET /api/words` pages it
  (`DEFAULT_LIMIT` 50; `limit` and `offset` are the query's, with no upper
  bound), newest first, and a list is put in order again for every request, so
  two pages fetched one after the other can miss a word and repeat another.
  **A snapshot is one request with a large `limit`.**
- **It holds failed scans.** Of the 19 rows then in the pen's `history_table`,
  the five typed `word` were `xiaomi` and four fragments: `GHe` (id 16),
  `Tbarley` (12), `J4` (10), `wenocont天` (9). A fragment comes back from the
  dictionary empty. A description also carries `language`, `en` or `zh`, and a
  `type` that can be `unknown`.
- **Two ways of writing a time.** The pen's `createTime` is "2026-12-15
  18:51:05"; the hub's `last_seen` is the same wall-clock with an offset,
  "2026-12-15T18:51:05+08:00" (`_moment` reads the pen's time as the hub's
  local time and gives it the offset). In sqlite `date()` of the second form is
  the day before, so a time is always cut to its first 19 characters before it
  is compared. The pen's clock was right at 21:00 (`Wed Dec 16 21:00:28 CST
  2026`, `ntpd` running).
- **The list reaches the hub late when the pen is away**: `sync_lookups.sh`
  posts from the pen, so a word looked up away from home is in the hub's list
  only once the pen is home. The pen's own table holds the last 30.
- The factory's own 生词本 (`words_table`, filled by hand) has 0 rows on this
  pen. Its page (`0016f595.qml`, 68 lines; `id: newWordsBookPage`, `property
  bool isNewWordsBookPage: true`) is a menu: an `AppFlickablePage` of
  `contentHeight` 262 holding a `Column` (top margin 6, spacing 4) of
  `SimpleRow`s about 48 high, a factory component with a `clicked` signal:
  英语生词本, 汉语生词本, a 4-px spacer, 导出生词本, 导出生词本帮助. The home's
  生词本 card opens it (`CastleHome.qml:62`). `SettingsVoiceRow.qml` is the way
  the factory's 设置 page got one cell more.

### 0.4 The screen's timer

- The stock app turns the backlight off after a time with no touch or key.
  **Measured** by reading `/sys/class/backlight/backlight/bl_power` every five
  seconds: the power key at 21:18:33 lit the screen and it was dark again at
  21:20:35, two minutes later, the cable in and nobody touching it. 0 is on, 1
  is dark. The app keeps running while it is dark (`autosleepmanager.cpp` logs
  a line a minute; `usb in using` does not keep it lit). The setting is
  `configManager.brightTime` (30, minutes, or −1).
- **The factory's own pages that run long switch that timer off**:
  `devManager.setScrBrightTimeTimerEnabled(false)` while they work and `(true)`
  when done (the scan page, the 对话翻译 page, the recorder's feedback page),
  and wake the screen with `devManager.openScr()`.

### 0.5 The hook, the hub and the pen as they are

- **The hook's loopback server** (`qt_load_hook.c`): one thread; a connection
  that says nothing for five seconds is dropped; a verb is `POST /<verb>` whose
  body lands in `/tmp/vibewand-pen-cmd/<verb>.in` and whose reply is the
  helper's stdout as JSON; `GET /state/<name>` serves
  `/tmp/vibewand-pen-cmd/<name>.json` and **8192 bytes at most**. The `.in`
  file of a verb stays as it was when a request comes with no body. So every
  verb answers at once or works detached, every reply and state file is small,
  and no verb trusts a body it did not just read.
- The detached idiom (`memo_once.sh`): `( trap '' HUP; exec "$0" sync ) >/dev/null 2>&1 </dev/null &`.
- Our pages set `slidePopEnabled` (an edge swipe pops the page) and none sets
  `textScanEnabled`, which the factory's tip handler asks for: on our pages the
  tip does not open the scan page.
- Hub: a hand-written asyncio HTTP server (`http.py`: `Router`, `Request` with
  `rest` for a `/*` route, `Response`); JSONL stores with `load`, `add`,
  `recent`; pages server-rendered in `pages.py`; forms read by `_form`, which
  keeps the first value of a name and **drops a blank one** (`parse_qs`);
  `openpyxl` is a dependency, used to export only; no multipart parsing and no
  script in the backend pages; `/api/pen/*` behind the Bearer token, and
  `/api/*` also open to a signed-in parent.
- The hub's brains: `HermesAgent` carries a system prompt and a session id,
  and the hub cannot switch off the tools Hermes has on its server;
  `AnthropicAgent` (GLM) has `MAX_TOKENS` = 512 and no tool unless a search key
  is given; `build_agent(allow_search=)`.
- Pen: `sync_lookups.sh` keeps a cursor that moves only after the hub took the
  batch, and copies the stock database before it reads it;
  `housekeeping.sh` runs once a minute and starts such work in the background;
  `pen_cmd.sh` hands a verb to a `*_once.sh` by prefix; `PenKit.js` has
  `post(verb, body, onDone)` and `readState(name, onFrame, onMissing)`;
  `VolumeKeys.qml` gives a page `tapped(key)` and `back()`.
- The home is full: 14 cards, `[3, 4, 3, 4]`, `pageCount: 4`
  (`tests/test_unified.py:230, 241, 253`). The rule for a page: words of 14 px
  or more, targets of 44 px or more (`AGENTS.md`, Product rules). A screen 320
  wide cannot give 26 letters 44 px each: there is no spelling keyboard on
  this pen.

### 0.6 What other products do

Read in the pages themselves, not from search summaries.

- **阿尔法蛋 AI 词典笔 X10** (<https://i.ifeng.com/c/8Bo7qCUV1C3>): the grade
  and the textbook's publisher are filled in once; it offers "报听写的时间、
  间隔时间以及报听写次数"; the child "按需默写在纸上"; when the round is over
  "孩子可以手动标记听写内容的对错，查看听写成绩", and "听写错误的内容可以一键添加到
  词典笔的生词本上".
- **华为智选有道智能词典笔** (<https://zhongce.sina.cn/interface/article/view/101967>):
  collected words, "报读时间和报读次数", paper, no grading described.
- **Quizlet, Spell mode**
  (<https://help.quizlet.com/hc/en-us/articles/360030645752-Studying-with-Spell-mode>):
  "Listen for the term or definition"; a misspelt word is spelled out; "you'll
  need to spell each word correctly twice".
- **Anki** (<https://docs.ankiweb.net/templates/fields.html>): a typed answer
  is compared with the field; `ci` "ignores capitalization".
- **不背单词** (<https://www.zhihu.com/question/387758612>): a txt with one
  word a line; its dictionary gives each word its meaning and voice, "无需
  手动编辑"; a word it lacks is not taken; "首先展示的意思和例句可能不是你主要想
  记忆的那个", and nobody can edit it after the import.
- **Snap Spell** (<https://marcx.app/zh-hans/snap-spell/custom-spelling-list-app>):
  "每种方式最后都进入同一个检查页面", "保存前先核对一遍"; British and American
  spellings both count; missed words come back on a schedule.
- **听写写** (<https://xiaoyienglish.com/>): "拍照识别，检查后保存"; on paper
  the child "需要自己对照、标记"; the next round "从薄弱项开始".

## 1. What is built, in one page

The child opens 听写, picks the looked-up words (生词本), the wrong words
(错词) or a word book, picks a scope, picks what the pen reads and how fast,
and starts. The pen reads one word after another on a timer, the child writes
the English on paper, and when the list is over the pen shows each answer and
the child taps 对了 or 错了. The score is shown, and the wrong words can be
heard again at once. Every round's marks stay on the pen and reach the hub
when the hub is in reach, within a minute of coming home.

The parent imports word books in the backend: a name and a box of English
words; the hub asks GLM for each Chinese meaning, the parent checks and
changes them on one page and saves; the pen fills what is left from the
factory dictionary. The parent sees every round in the backend.

## 2. Sources, scopes and what a round is

### 2.1 Three sources

- `words`, 生词本: the hub's looked-up words and the pen's own last 30 lookups,
  cached on the pen. **Only words the factory dictionary knows are dictated**,
  matched without regard to case by one scan; the answer is the dictionary's
  spelling: the head written as the text came in when there is one, else the
  all-lower-case one, else the first (`Monday` for a scan that left `monday`;
  `polish` stays `polish` though `Polish` exists). A fragment (`GHe`, `J4`) is passed over in silence.
  The Chinese of such a word is the first sense of the newest `detail` kept for
  it, cut at its first `；` or `，` and at 12 characters; when that is empty,
  the dictionary's short meaning, then its first sense.
- `wrong`, 错词: every word whose latest mark is 错了, from whatever source it
  came, counted on the pen from its own results, so it is right with the hub
  away.
- `book:<id>`: a word book the parent imported, cached on the pen. Its words
  are dictated as the parent confirmed them, whether the dictionary knows them
  or not; the Chinese is the one the parent confirmed, and when the parent left
  it empty, the dictionary's (the same chain as above).

A word is one thing across sources: two rows that fold to the same lower-case
text are one word, and the spelling shown is the dictionary's when it has one.

### 2.2 Scopes

- 生词本: `today`, `3d`, `7d`, `r50`, `r100`. A day is the pen's calendar day;
  三天 and 七天 count back from it, the day included; every time is cut to its
  first 19 characters first (section 0.3). The two random scopes draw from
  every known looked-up word. A scope with fewer words than asked for is what
  there is. A scope with none is drawn dim and takes no tap.
- 错词: all of them, in the order they were marked wrong.
- A word book: the whole book, in its order.

The counts of 生词本 are computed over the hub's list and the pen's own last 30
lookups, a word in both taking the later time. With the hub away they are
right for the pen's own 30 and the cache for the rest, and the page says
"离线".

### 2.3 What the pen reads, and how fast

- `mode`: `en` (the pen says the English) or `zh` (the pen says the Chinese).
  The child writes the English either way.
- `gap`: the seconds between the starts of two words: 10, 15 or 20. Default 10.
- Every word is read twice inside its slot (section 7 says how).
- Both choices are remembered on the pen (`prefs.json`) from one round to the
  next.

### 2.4 A round, phase by phase

1. **Reading.** At the start of each slot the pen reads the word twice. The
   screen shows the count ("3 / 10") and a bar that empties over the gap, and
   no word: as in a class, the child listens. Three buttons: 再读, 提示, 暂停;
   and 结束. When the last slot is over, the round goes on to the marking by
   itself. **提示** gives the other language: in a Chinese round the first
   letter and the number of letters of the English; in an English round the
   Chinese meaning. It never gives the English sound in a Chinese round. A
   word given a hint is marked as such in the results, and the score says how
   many. **暂停** stops the timer and the sound until 继续; the round is also
   paused by itself when the page is left. **结束** stops the reading there:
   the words not read leave the round.
2. **Marking.** One answer at a time: the word in large type, the Chinese
   under it, the pen saying the English once; two buttons, 对了 and 错了; 上一个
   takes a mis-tap back while the page is still there. The marks live in the
   session until the last word is marked.
3. **Score.** "对了 7 个", "错了 3 个 · 用了提示 1 个", and 错的再听一遍 when
   there are wrong words: a new round of exactly those, read on the same
   timer, marked the same way.

The mark is the child's own (阿尔法蛋 X10 and 听写写 do the same); the backend
says so and does not call it a score.

### 2.5 What a round leaves behind, and when

**A round's marks are published once**: when its last word is marked, or when
the child leaves the marking page, in which case the round ends with the words
marked so far and the rest are dropped. Until then they are only in
`session.json`, so 上一个 can take one back and nothing has left the pen. A
round that was read but never marked leaves nothing. One line per mark in the
pen's `results.jsonl`:

```
{"id":"20261216T214005-431-a7f3-1-3","at":"2026-12-16T21:41:12",
 "source":"words","scope":"today","mode":"zh","gap":10,"round":1,"of":10,
 "hint":false,"text":"elephant","ok":true}
```

`id` is the session's id, the round and the word's place. The session id is
the start to the second, the helper's pid and four hexadecimal characters from
`/dev/urandom`, so two rounds started in one second, or after the pen's clock
moved, never share one. `of` is how many words the round held, so a round
ended early is shown as what it was ("标了 3 / 10").

### 2.6 Out of this version

A scan of the written word to compare (the factory OCR has not been tried on a
child's pencil hand); accepting a second spelling of a word; typing a spelling;
语文词语; built-in lists out of the factory dictionary; a photograph of a word
list imported (the hub's OCR reads one NV12 frame of 640 by 480, not a phone
photograph); a file upload (the box is what the owner asked for; the hub has no
multipart parsing today); editing a saved book (delete it and import again).

## 3. Where things live

**On the hub** (`config.py` gets the two paths):

| Path | What |
| --- | --- |
| `data/wordbooks.jsonl` | one line per change: `{"op":"put","at":…,"book":{…}}` or `{"op":"delete","id":…,"at":…}`; the latest line for an id wins |
| `data/dictation.jsonl` | the marks as the pen sent them, one line each, never rewritten |

A book is `{"id","name","updated","entries":[{"text","hint"}]}`; `id` is made
at the save (`wb-` and 12 hexadecimal characters), `name` at most 40
characters, at most 200 entries (2026-12-17: the pen dictates a book whole and caps a
round at 200), `text` at most 40, `hint` at most 30.

**On the pen**, `/userdata/vibewand/dictation/`:

| File | What |
| --- | --- |
| `CURRENT` | the name of the generation in use; a reader takes it once per command |
| `gen/<n>/words.tsv` | the looked-up words as the hub has them: `text`, `last_seen`, `times`, `detail` |
| `gen/<n>/local.tsv` | the pen's own last 30 lookups, same columns, from a copy of the stock database |
| `gen/<n>/dict.tsv` | what the factory dictionary said of a word: `text` as asked, `headword`, `short` |
| `gen/<n>/books.tsv`, `gen/<n>/books/<id>.tsv` | the index (`id`, `name`, `updated`, `count`) and each book (`text`, `hint`) |
| `results.jsonl`, `results.cursor`, `results-bad.jsonl` | the marks, how many lines the hub took, and the lines the hub refused, kept and never sent again |
| `prefs.json` | `{"mode":"en","gap":10}` |
| `session.json` | the round in progress (section 5) |
| `sync.lock`, `sync-state.json` | one sync at a time, and what the last one did |

The files are tab-separated, one line a record, with every tab and newline
inside a field changed to a space before it is written. **A sync builds a new
generation under `gen/<n>/` in full, carries into it what still holds, and
then writes `CURRENT` (`CURRENT.tmp`, then `rename`)**: that one rename is the
moment the new list is in use. A sync that fails half way leaves `CURRENT`
where it was, and the old generation serves. `results.jsonl` is appended line
by line; the cursor moves after the rename of its own `.tmp`. Nothing here is
in git: word books are the owner's, and the repository is pushed to GitHub.

## 4. The hub

### 4.1 Two stores and four routes for the pen

- `wordbooks.py`: `Entry(text, hint)`, `WordBook(id, name, updated, entries)`,
  `JsonlWordBookStore(path)` with `load`, `list`, `get`, `put`, `delete`.
- `dictation.py`: `Mark` as the line above, `JsonlMarkStore(path)` with `load`,
  `add_many(marks) -> list[Mark]` (the marks it did not have before),
  `recent`, `by_word` (right and wrong counts per word).
- Routes, behind the Bearer token like every `/api/pen/*`:
  - `GET /api/pen/wordbooks` → `{"ok":true,"books":[{"id","name","updated","count"}]}`
  - `GET /api/pen/wordbooks/*` → the suffix must be one book id (`wb-` and
    12 hexadecimal characters, or 404) → `{"ok":true,"book":{…}}`
  - `POST /api/pen/dictation/results` → `{"ok":true,"taken":["<id>",…],"rejected":[{"id":…,"error":…}]}`
  - `GET /api/dictation` → the marks, paged as `/api/words` is.
- A mark is taken when its line is whole: an `id` of at most 80 characters, an
  `at` that parses, a `text` of at most 40, `ok` true or false, a `source` that
  is `words`, `wrong` or `book:<id>` of a book the hub knows, and the rest of
  the fields of the right kind. A line the store already has is taken too
  (nothing new, nothing wrong). A batch is never refused as a whole.
- The looked-up words need nothing new: `/api/words` is on the hub 203 runs
  today, so 生词本听写 works before the new release is switched. The pen asks
  for the list in one request, `?limit=100000`. Word books and results wait for
  that switch; until it a 404 on the two new routes is "not yet", never an
  error.

### 4.2 Importing a word book

1. **The box.** On the backend's 词书 page: a name and a textarea, at most 64
   KB. A line is a word, then optionally its Chinese. The English part is the
   run of letters, apostrophes and hyphens, with single spaces between words,
   from the start of the line; the Chinese part is what follows the first
   Chinese character, after an optional separator (`<TAB>`, `|`, `｜`, `,`,
   `，`, `:` or `：`). `ice cream 冰淇淋` is one pair. Any other line is listed
   as not understood and left out. `wordbooks.parse_lines(text)` does it, folds
   duplicates by `casefold` (the first stays) and flags a word too long or
   without letters. At most 200 entries, the pen's longest round.
2. **A draft on the hub.** What was parsed is kept on the hub as a draft, with
   an id of its own, bound to the parent's signed-in session, for thirty
   minutes; a session keeps at most five. Nothing of a draft travels through
   the browser but its id and the meanings the parent changed.
3. **The meanings.** For a word brought without a Chinese, the hub asks GLM
   alone (the direct API, no tool, no persona; Hermes is not asked, since its
   court persona and its tools are not the hub's to switch off here), in
   batches of 25 words, each within 12 seconds and 512 output tokens, at most
   50 words and 30 seconds at a click: a numbered list in, `n<TAB>meaning` out,
   a meaning of at most 12 characters, put on its row by its number and dropped
   when the row or the form is wrong. The check page says how many words still
   have no meaning, and 「再补 50 个释义」 asks for the next fifty. When GLM
   does not answer the draft is kept as it is, the page says so, and the words
   stay empty: the pen will try the factory dictionary.
4. **The check page.** Every word with its meaning in a box the parent can
   change, the flags beside it, the count on top. A meaning cleared is empty
   on purpose and stays empty. Three ways on:
   - 「保存」: the meanings on the page go into the draft, the draft is checked
     again, the book is written with an id made by the hub and the draft is
     consumed. A second POST of the same draft makes no second book: it lands
     on the list.
   - 「返回修改」: the meanings on the page go into the draft and the box comes
     back with its text rebuilt from it, a word and its meaning a line.
   - 「再补 50 个释义」: the same, then the meanings of the next fifty.
5. The list: 导出 CSV and Excel, and 删除 (a second tap confirms), both in this
   version.

### 4.3 The backend's pages

- **词书** (`/wordbooks`): the list (name, words, updated) with export and
  delete, and 新建词书. POST `/wordbooks/preview`, `/wordbooks/more`,
  `/wordbooks/back`, `/wordbooks/save`, `/wordbooks/delete`.
- **听写** (`/dictation`): per source (生词本, 错词, each book) the rounds, the
  words marked, right and wrong; the words marked wrong most; the latest rounds
  (when, source, scope, what was read, right of how many marked, and of how
  many words the round held); export CSV and Excel. The nav gets 词书 and 听写.

## 5. The helper: `dict_once.sh <verb>`

Runs from RAM and from flash like every helper: busybox sh, `sqlite3` for
every piece of text and JSON, `flock` for one at a time, `curl -4` with
`--connect-timeout 2` and a total `-m` on every call, and `flock`, `curl`,
`date` and the directories overridable by the environment so the tests can run
it on the Mac. The body of a call is in `$WORK/dict-<verb>.in`; a verb that
needs a body and finds it missing, not JSON, or without the fields it names
answers `{"ok":false,"error":"no_body"}` and does nothing. A verb answers at
once or starts its work detached with all three streams let go.

**Every answer carries the frame**, the whole of what the page may show, under
a kilobyte:

```
{"ok":true,"sid":"20261216T214005-431-a7f3","phase":"reading","paused":false,
 "round":1,"pos":2,"count":10,"of":10,"mode":"zh","gap":10,
 "text":"elephant","zh":"大象","hinted":false,"hint":"",
 "right":0,"wrong":0,"hinted_n":0,"stale":false}
```

`text` and `zh` are the word at `pos` and its Chinese, cut to 120 characters.
In the reading the page never draws `text` or `zh`. `stale` is true when a
change was asked of a word that is not the one in place (a late reply, a
double tap): nothing moved.

| Verb | Body | What it does |
| --- | --- | --- |
| `dict-sync` | none | starts a sync (section 9) and returns at once |
| `dict-state` | none | what the last sync did, read from the state file |
| `dict-sources` | none | the list for the first page with its counts, and the saved preferences |
| `dict-prefs` | `{"mode","gap"}` | remembers them |
| `dict-open` | `{"source","scope","mode","gap"}` | picks the words, writes a new `session.json`: phase `reading`, round 1, pos 0 |
| `dict-resume` | `{"sid"}` or none | the frame of the session in place; a session in its reading comes back paused |
| `dict-next` | `{"sid","pos"}` | the slot of word `pos` is over: that word is `read`, `pos` moves on; after the last, phase `marking`, pos 0 |
| `dict-say` | `{"sid","pos"}` | in a Chinese round: the Chinese of word `pos`, read as section 7 says |
| `dict-hint` | `{"sid","pos"}` | notes a hint on the word in place; the frame's `hint` is what to show |
| `dict-pause`, `dict-continue` | `{"sid"}` | the timer's state, kept so that it survives a restart of the app |
| `dict-end` | `{"sid"}` | reading → marking: the words not read leave the round, `of` is what was read |
| `dict-mark` | `{"sid","pos","ok"}` | marks the word in place and moves on; the last one publishes the round and the phase is `done` |
| `dict-back` | `{"sid","pos"}` | one word back, its mark still changeable |
| `dict-again` | `{"sid"}` | a new round, round + 1, of the words marked wrong in the last one; phase `reading` |
| `dict-leave` | `{"sid"}` | the run page was left: a reading is paused and kept; a marking publishes the words marked so far and the phase is `done` |
| `dict-close` | `{"sid"}` | the score page was left: `session.json` goes |

**Picking the words** (`dict-open`) is `sqlite3` over the files of the current
generation: `words.tsv` joined to `local.tsv` and `dict.tsv` for `words` (a row
is a candidate when `dict.tsv` has a headword for it), `results.jsonl` for
`wrong`, `books/<id>.tsv` for a book. The day bounds come from sqlite's own
calendar (`date('now','localtime')`, `'-2 days'`, `'-6 days'`), since busybox
`date` has no `-d`; every time is cut to 19 characters first; the random
scopes use `order by random()`; a round holds at most 200 words.

**`session.json`**:

```
{"sid":"20261216T214005-431-a7f3","source":"words","scope":"today","mode":"zh",
 "gap":10,"at":"2026-12-16T21:40:05","phase":"reading","paused":false,
 "round":1,"pos":0,"of":10,
 "words":[{"text":"elephant","head":"elephant","zh":"大象","hinted":false,
           "ok":null,"read":false}]}
```

It is written whole (`session.tmp`, then `rename`) after every verb, so a
restart of the app loses nothing that was not yet published.

**`dict-say` in detail.** The helper stops whatever is sounding
(`stop_speech.sh`), adds one to a counter in `/tmp/vibewand-pen-cmd/dict-say.n`,
and starts detached: the plan's voice with the request `speak_once.sh` makes,
under `--connect-timeout 2 --speed-limit 1 --speed-time 3 -m 12` (so a plan
that says nothing for three seconds is given up), played by `aplay` as it
arrives; when that gives no sound, the pen's own voice (`vibewandd --tts-test`),
once; then, a second and a half after the sound ended, the same once more,
unless the counter moved (a newer 再读, the next word, a pause or the page
left). A round in Chinese is held by the helper's speaker from the first word
to the last; the page only tells it which word.

## 6. The pages and their hit boxes

320 by 170; the back key 56 by 44 where every page of ours has it; words of
14 px or more and targets of 44 px or more, said in a test and checked in a
picture from the pen's own Qt before any batch. A target takes a tap only when
it is whole on the screen.

### 6.1 `DictationPage.qml`: choose (three states of one page)

**Sources.** Title 听写. A status line at y 44 to 58 (13 px, not tappable):
"已更新", "离线" or "正在更新…". A list from y 60 to 164, 104 px, clipped, that
settles on a row: two rows are seen whole, and no part of a third is at rest.

| Row (304 by 48 at x 8, 4 apart) | Line 1 (16 px) | Line 2 (12 px) |
| --- | --- | --- |
| only when a session waits | 继续上次听写 | 3 / 10 · 听写中, or 对答案 3 / 10 |
| `words` | 生词本 | 今天 3 · 三天 12 · 七天 40 · 共 156 |
| `wrong` | 错词 | 5 个词 |
| a book | its name | 20 词 · 错过 3 |

**Scope.** Title: 生词本 · 选范围 (or 错词, or the book's name). For 生词本,
two rows of buttons, the label 16 px and the count 12 px under it:

| Button | x | y | w | h |
| --- | --- | --- | --- | --- |
| 当天 | 8 | 52 | 96 | 44 |
| 三天 | 116 | 52 | 96 | 44 |
| 七天 | 224 | 52 | 96 | 44 |
| 随机 50 | 8 | 104 | 150 | 44 |
| 随机 100 | 162 | 104 | 150 | 44 |

For 错词 and a book, one button 全部 at 8, 52, 304 by 44 with the count.

**Setup.** Title: 怎么读. One row of **five** toggles, the chosen one gold;
then the start; then a line:

| Thing | x | y | w | h |
| --- | --- | --- | --- | --- |
| 听英文 | 8 | 52 | 64 | 44 |
| 听中文 | 78 | 52 | 64 | 44 |
| 10 秒 | 154 | 52 | 48 | 44 |
| 15 秒 | 208 | 52 | 48 | 44 |
| 20 秒 | 262 | 52 | 48 | 44 |
| 开始听写 (20 px) | 8 | 104 | 304 | 44 |
| "12 个词，大约 2 分钟" (13 px, not tappable) | 8 | 152 | 304 | 16 |

So the child's road is three taps: the source, the scope, 开始听写.

### 6.2 `DictationRunPage.qml`: the round (three states)

**Reading.**

| Thing | x | y | w | h |
| --- | --- | --- | --- | --- |
| back key (leaves; `dict-leave`) | 0 | 0 | 56 | 44 |
| "听写 · 生词本 当天" (13 px) | 64 | 0 | 180 | 44 |
| "3 / 10" (16 px) | 244 | 0 | 68 | 44 |
| the bar of the gap (6 px, not tappable) | 8 | 46 | 304 | 6 |
| 再读 | 8 | 60 | 96 | 44 |
| 提示 | 112 | 60 | 96 | 44 |
| 暂停, then 继续 | 216 | 60 | 96 | 44 |
| the hint (16 px, blank until 提示; 2 lines when long) | 8 | 112 | 224 | 40 |
| 结束 | 240 | 112 | 72 | 44 |

The hint line shows "e _ _ _ _ _ _ _（8 个字母）" in a Chinese round, or the
Chinese meaning in an English round, in two lines of at most 14 glyphs at 16 px
when it is long. The bar empties over the gap and fills again at the next
word.

**Marking.**

| Thing | x | y | w | h |
| --- | --- | --- | --- | --- |
| back key (keeps what is marked, ends the round there; `dict-leave`) | 0 | 0 | 56 | 44 |
| "对答案" (13 px) | 64 | 0 | 90 | 44 |
| "3 / 10" (16 px) | 154 | 0 | 70 | 44 |
| 上一个 (from the second word) | 248 | 0 | 64 | 44 |
| the word (28 px, centred; 22, 18 or 16 px when long, then two lines) | 8 | 52 | 240 | 40 |
| the Chinese (16 px, one or two lines) | 8 | 94 | 240 | 36 |
| 再读 (the speaker) | 256 | 52 | 56 | 44 |
| 对了 | 8 | 118 | 146 | 44 |
| 错了 | 166 | 118 | 146 | 44 |

A word of 40 letters is set at 16 px on two lines of 20; a meaning of 30
characters at 14 px in two lines of 15; the test draws the longest of each.

**Score.**

| Thing | x | y | w | h |
| --- | --- | --- | --- | --- |
| back key (回到听写; `dict-close`) | 0 | 0 | 56 | 44 |
| "对了 7 个" (24 px, centred) | 8 | 44 | 304 | 32 |
| "错了 3 个 · 用了提示 1 个" (16 px) | 8 | 82 | 304 | 22 |
| 错的再听一遍, when there are wrong words | 8 | 118 | 196 | 44 |
| 回到听写 (also the back key; full width 304 at x 8 when there is no wrong word) | 212 | 118 | 100 | 44 |

**The notice that a word has no Chinese** ("没有中文释义，读的是英文") takes the
place of the hint line in the reading and of the Chinese line in the marking.

### 6.3 The keys

`VolumeKeys.qml` on both pages, as on every page of ours. A tap of 音量− is 再读
and of 音量+ is 提示 while the pen reads; 音量− is 上一个 and 音量+ is 再读 in
the marking. The back gesture is as everywhere. No key talks.

### 6.4 Time, and every way out

The slot timer is the page's own `Timer`; at the end of every slot it calls
`dict-next`, and a reply with `stale` true is ignored. When the run page opens
it calls `dict-resume`, and a session in its reading comes back **paused**, with
继续 on the screen: the child says when it goes on.

| Way out | What happens |
| --- | --- |
| back key or the back gesture | `dict-leave`: sound stopped, timer released; a reading waits, a marking publishes its marked words |
| edge swipe | switched off on the run page (`slidePopEnabled: false`), on everywhere else |
| the tip | nothing, as on our other pages |
| the screen's timer | held off from `dict-open` and `dict-continue` to `dict-pause`, `dict-leave` and `dict-close`, and by `Component.onDestruction` |
| the app restarted | the timer is the process's own and starts enabled (to verify); the session is in its file and the first page offers 继续上次听写 |
| the power key, the screen dark | the sound goes on; on the power key the page is there, paused |

## 7. Pronunciation

- **English**: `ttsManager.stop()`, then `ttsManager.play(text, "en-US")` at the
  start of the slot, the factory speaker button's own path, offline; the second
  reading two seconds and a half after the first call, whatever `isPlaying`
  says (the engine synthesizes before it plays). 再读 is `stop()` and the pair
  again. `dict-next`, 暂停 and every way out call `stop()` first.
- **Chinese**: `dict-say` (section 5); the sound is the plan's chosen voice on
  any network, the pen's own with none. `dict-next`, 暂停 and every way out run
  `stop_speech.sh`.
- **One utterance a slot**: a sound that did not begin inside its slot is not
  begun at all (the counter of `dict-say`), so a late plan voice never speaks
  over the next word.
- **The dictionary pen comes first**: the factory's own pronunciation of a scan
  silences `aplay` (the rule `stop_speech.sh` stands on), and a round of 听写
  never holds the speaker against it.
- **A word is read when its slot began.** Nothing confirms that a sound was
  heard: when neither voice answers, the child hears nothing, and 再读 or 结束
  are there.

## 8. Where 听写 is opened: the owner's word

The repository's rule (`AGENTS.md`, Product rules) is that a new function
enters the home as a tile the size of the others, and that the home gets a
page where the grid is full. Two ways were put to the owner: **A**, a row 听写
in the factory's 生词本 page (an exception to the rule, and my recommendation),
and **B**, a tile on the home, which needed a fifth page. The owner answered
“B” on 2026-12-17, and three layouts of a fifth page were drawn for a pick
(`docs/design/home-dictation/`: 听写 alone on the last page, alone as the
second page, or beside 生词本 on a second page named 生词). Then the owner laid
out the whole home again: “我觉得可以是首页 3 个，查词典、AI 聊天、录音。其他
页面都是 4 个卡片，归归类排就可以了”.

So the home stays at four pages, and no page is opened. The first page, named
常用, holds three tall cards: 查词典, AI 聊天 and 录音. 说与听 would hold four
wide cards, but another session dropped 朗读 that morning on the owner's word
(“这个功能没什么用，删掉”, `08f6db1`), so it holds three tall cards. Each of
the other two pages holds four wide cards (148 by 58), grouped by what they are
for:

| page | cards |
| --- | --- |
| 常用 | 查词典, AI 聊天, 录音 (tall, 96 by 124) |
| 说与听 | 对话翻译, 语音速记, 识图朗读 (tall) |
| 记录与设置 | 生词本, **听写**, 历史记录, 设置 |
| 音乐 | 调音器, 音乐工具箱, 变声魔法, 城市电台 |

听写 stands beside 生词本, the book it dictates from: two drags from the home
(or one tap on the pager's third diamond) and a tap. Its card is
`["dictation", "听写", 2, 160, 24, 148, 58, "dictation", "page",
"DictationPage.qml"]` in `CastleHome.qml`; the tap opens `DictationPage.qml`
on the stock page stack like every other card of ours. Its art is drawn by
`scripts/build_home_art.py`: a pencil over three ruled lines with a star, the
light `#8fe6ff`, the name in sixteen pixels like every wide card. The grouping
is mine, for the owner left it to me (“归归类排就可以了”); the pages are pinned
in `tests/test_unified.py`, so a regrouping is one edit of the table and of
that test. The six cards of the two pages of three (查词典, AI 聊天, 录音,
对话翻译, 语音速记, 识图朗读) are drawn in the tall sizes; the eight of the two
pages of four in the wide ones.

The unmerged `poteto/music-library` branch reshapes the home too (its pick E of
2026-12-16: 我的音乐 takes a wide slot on 说与听 and 记录与设置 becomes four
wide cards). At the merge the owner's word of 2026-12-17 is the later one, and
我的音乐 needs a place of its own: a seventeenth card makes five on a page,
which the rule does not allow, so the music session and the owner decide.

## 9. Keeping the pen and the hub in step

`dict-sync` runs when the first page opens, when the score page is left, and
once a minute from `housekeeping.sh` (so that a round made away from home is
in the backend within a minute of the pen coming home). It takes the lock for
the worker alone, and returns at once. The worker:

1. **The pen's own, with no network**: a copy of the stock database (the journal
   with it, `integrity_check` ok) → `local.tsv` of the new generation; every
   text not yet in `dict.tsv` asked of the factory dictionary in one query, a
   scan by `lower(text)` of about a second for five hundred words, the headword
   and the Chinese chosen as section 2.1 says. So the counts of 当天 are right
   on a day away from home, with or without credentials, and the minute's tick
   scans nothing when no word is new.
2. The marks after `results.cursor`, in batches of 50, to
   `POST /api/pen/dictation/results`. The lines the hub names in `taken` and in
   `rejected` are passed: the cursor moves over them, and a rejected line is
   copied to `results-bad.jsonl` with its reason and never sent again. The
   others are retried next time.
3. `GET /api/pen/wordbooks` and each book whose `updated` moved. A 404 is
   "the hub does not have word books yet": the generation keeps the books it
   had.
4. `GET /api/words?limit=100000` → `words.tsv`.
5. `CURRENT` is written last.

With no `api_url` or `api_token` in `config.json`, step 1 runs and the rest is
skipped: the state says `away`. A failure at any step is not an error: the
steps after it are skipped, what was taken is kept, and the state says `away`
with the time of the last `done`. `sync-state.json` is also written to
`/tmp/vibewand-pen-cmd/dictation.json` (small, under the hook's 8192 bytes) for
the page:

```
{"sync":"done","at":"2026-12-16T21:40:05","sent":3,"words":156,"books":2,"bad":0}
```

## 10. What has to change in what stands

- Three files on the pen are shared with other sessions, and the batch carries
  the trunk's version of each plus these lines, read on the pen right before
  the write and compared with the trunk (another session's change on the pen is
  merged into the file that goes on, never replaced):
  - `pen-unified/pen_cmd.sh`: `dict-*) exec "$UNIFIED/dict_once.sh" "$verb" ;;`
  - `pen-unified/CastleHome.qml`: the card `dictation` and the pages laid out
    again (section 8); batch `dictation-1` carries the home and the fourteen
    pictures that differ from the trunk before it, so that one apply puts the
    card and the pages it opens on the pen together
  - `pen-scripts/housekeeping.sh`: one line beside the one that starts
    `sync_lookups.sh`:
    `[ -x "$VW_DIR/unified/dict_once.sh" ] && "$VW_DIR/unified/dict_once.sh" dict-sync >/dev/null 2>&1 &`
- `src/pen_hub/app.py` (routes), `config.py` (paths), `pages.py` (two pages,
  the nav), `README.md` and `docs/reference.md` (rows and routes).
- `docs/brief.md` gets a section 11 with the requirement:

| # | 需求 | 上线判据 | 证据 |
| --- | --- | --- | --- |
| RD1 | 导入词书 | 家长在后台填词书名、在输入框里录英文单词，核对页上看到每个词的中文并能改，保存后词书出现在笔的听写列表里 | 后台截图，笔上列表的截图 |
| RD2 | 生词本听写 | 选生词本，选当天、三天、七天、随机 50 或随机 100，笔按间隔读完，孩子在纸上写英文，听完逐个标对错，看到成绩 | 真笔录像的时间点 |
| RD3 | 词书听写 | 选一本词书，整本按顺序听写 | 录像 |
| RD4 | 两种播报 | 听英文、听中文各一轮，都写英文 | 录像 |
| RD5 | 错词 | 标错的词进错词，能单独再听一遍 | 录像 |
| RD6 | 离线 | 不连家里服务器，用上次同步的内容听完一轮并标完；回家后一分钟内成绩出现在后台 | 录像，后台截图 |

- Tests: `tests/test_wordbooks.py` (the parse, the store, the routes, the
  draft's round trip with a cleared meaning and a double save), `tests/test_dictation.py`
  (the marks store: taken, already there, rejected), `tests/test_dictation_pages.py`
  (the backend's two pages), `tests/test_dict_once.py` (every verb on the Mac
  against a dictionary built by the test and a hub stubbed by the environment:
  scopes and their counts round midnight, the fragments passed over, the headword rule (`monday` to `Monday`, `polish` stays
  `polish`),
  the wrong list, `again`, `back`, `stale` on a wrong place, publishing once,
  a sync that stops at each step, a rejected line), and the hit boxes of the
  two pages, the longest word and meaning, in the test that holds the others.
- The batch `pen-batches/dictation-1/`: a `manifest` in the form
  `pen_batch.sh` reads (`local | remote | mode`), naming the helper, the two
  pages, the button, the hand-over file, the shared dispatcher and housekeeping,
  the home with its card and the fourteen pictures that differ from the trunk
  before it (twenty-one files; `tests/test_unified.py` holds the list). Its
  `make.sh` copies them from the trunk's sources. Right before the write the
  pen's dispatcher is read again: what goes on is the trunk's with the lines
  another session has on the pen and not yet in the trunk (the music library's
  `lib-*`), so nobody's verb is taken off the pen. `tools/pen_batch.sh plan|check|apply` as for every
  batch: checked in RAM first; the backup is `pen-hub-bak/dictation-1/` on the
  pen and `sogou-wand/pen-backups/dictation-1/` on the Mac; the rollback is
  `tools/pen_batch.sh rollback dictation-1`. Before the stock app is restarted
  for the check: `/userdata/system/dicpen` not in state `T`, the app its child,
  no other adb client, nothing new under `pen-hub-bak`, the bind mount short.
- `sim/`, `tests/e2e/` and `contracts/wand.py` are not touched.
- Evidence for `docs/verification.md`, each with its time: a round read with
  the screen lit for three minutes; the screen dark again two minutes after
  the page was left; the sound stopped by a scan's pronunciation and by the
  next word; a mark taken back before the publish and right in the backend; a
  round made away from home in the backend within a minute of coming home; the
  card among its neighbours on 记录与设置, tapped by a finger; every page tapped by a finger.

## 11. Build order

1. The hub's stores, the parse, the routes and the draft, with their tests.
2. `dict_once.sh` with `tests/test_dict_once.py`.
3. The probes of section 12 on the real pen, in RAM.
4. The two pages and the lines in the shared files, a picture of every page
   from the pen's own Qt; the home's card (section 8).
5. The batch, the docs, the brief's section 11, and the pen.

## 12. What only the real pen can tell

1. **The screen through a round.** That `devManager.setScrBrightTimeTimerEnabled(false)`
   keeps it lit for three minutes with no touch; that it is dark again two
   minutes after the page was left (the pen's own timeout); and that after the
   app is restarted it goes dark by itself without our page.
2. **Sound.** That `ttsManager.play(word, "en-US")` makes sound from one of our
   pages and how long a word takes from the call to the last sound; how the
   plan's voice and the pen's own say a short Chinese meaning and how long each
   takes to start; that a plan that says nothing is given up in three seconds
   and the pen's own voice follows; that the next word's reading cuts the one
   before; the owner's ears for the voices, the volume above zero.
3. **The card** (section 8): that a finger's tap on 听写, a wide card of 记录与设置
   laid out again, opens `DictationPage.qml` on the stock page stack and that its
   neighbours still take their taps; the four pages as drawn by the pen's own Qt,
   then a finger.
4. **The dictionary with a thousand asked words**: the scan took a second for
   five hundred (22:35); a whole first sync's worth is to be timed, the stock
   app running.
5. **A round by hand.** Paper, a pencil, and whether 10, 15 or 20 seconds
   suits a grade-4 hand.

## 13. Risks

- The screen goes dark in a round if the factory's switch does not hold: the
  sound goes on (the app runs with a dark screen), and the page shows 继续 after
  the power key. There is no second way planned.
- The plan's voice takes a second or two to start: in a Chinese round the
  first word may sound late in its slot. The slot timer does not wait, and a
  sound that comes after its slot is dropped.
- GLM at import may give a sense the parent did not mean, or nothing when its
  key is over its cap: the check page is where it is changed, and a line left
  empty is the dictionary's.
- A mark is the child's own; a parent reading the backend knows it.
- The hub half is live on 203 only after its release is switched, which waits
  for the environment file.
- Three files on the pen are shared: before the batch, look at
  `/userdata/vibewand/unified/` and the newest `pen-hub-bak`, and write only
  what this feature owns plus those three, merged.

## 14. Not verified

Everything in section 12; the time a sync takes over Wi‑Fi with a thousand
looked-up words in one request; GLM's answers for a list of fifty words; and
every page, until a person has tapped it.

## 15. The review, and what became of it

The `reviewer` agent read the first draft at 21:50 on 2026-12-16 and found 3
blockers, 12 major and 2 minor findings. Each was checked against the code
before it was taken.

| Finding | What changed |
| --- | --- |
| Blocker: the run page could not learn the current word, and no verb moved the reading on | every answer carries the frame; `dict-resume`, `dict-next`, `dict-pause` and `dict-continue`; a change asked of the wrong word is `stale` (section 5) |
| Blocker: speech inside a ten-second slot could run over the next word or a scan | one utterance a slot, cut by the counter; the plan given up after three silent seconds; `ttsManager.stop()` before every reading; `stop_speech.sh` on every way out (section 7) |
| Blocker: a mark changed after leaving could never reach the hub | marks live in the session and are published once (section 2.5) |
| Major: the ways out of a round, and the screen's timer | the table in section 6.4; the edge swipe off on the run page; the synthetic key dropped |
| Major: 当天 away from home depended on three network steps first | the pen's own data is step 1, with no network (section 9) |
| Major: files renamed one by one; `/api/words` paged | generations and `CURRENT`; one request (sections 3, 4.1) |
| Major: a 200 that skipped a line moved the cursor past it; no upload on coming home | `taken` and `rejected`; the minute's tick from `housekeeping.sh` (sections 4.1, 9) |
| Major: case, empty meanings, two ways to write a time | matched by one scan and the rule for the headword (the folded table the review suggested is gone, see below); the chain of Chinese; 19 characters (sections 0.2, 0.3, 2.1, 5) |
| Major: encodings, one thread, stale `.in` | fields without tabs or newlines, every verb quick or detached, a body checked before use (sections 3, 5) |
| Major: the check page lost edits and blanks | a draft on the hub; a cleared meaning stays cleared (section 4.2) |
| Major: 2,000 meanings in one call; Hermes' persona and tools | GLM alone, 25 a batch, 50 a click (section 4.2) |
| Major: a six-pixel strip that could take a tap; a long word or meaning overflowing | the list clipped and settled on a row; the type steps down and wraps (section 6) |
| Major: `newWordsBookPage` is an id, not a property; the overlay | `isNewWordsBookPage`; the factory's `SimpleRow` and its `clicked` (section 8) |
| Major: a row is not a tile, which the rule asks | waits for the owner's word (section 8) |
| Major: the batch, the ownership check, the evidence | section 10 |
| Minor: routes, export and delete | the suffix checked, the POST routes named, both in this version (section 4) |
| Minor: six toggles, a minute | five; two minutes (sections 6.1, 12) |
| After the review, measured on the pen at 22:35: the lower-cased headwords are not unique (1,274 folds shared), and one scan takes a second where loading a table of folds takes four | no `fold.tsv`; one scan a sync for the words not yet known; the rule for the headword (sections 0.2, 2.1, 9) |
