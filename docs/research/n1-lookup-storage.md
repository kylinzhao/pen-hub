# N1: where the stock app keeps lookups, and how they can reach the hub

Read on 2026-12-13 from `../backups/` after `SHA256SUMS.txt` verified: the `userdata_*` tars, `p_oem.img`, and the symbols,
DWARF and Qt resources of `dicpen.factory.bin`. `p_oem.img` was read with a Python ext2 reader and nothing was mounted.
Its `/oem/bin/dicpen` has the SHA-256 of `dicpen.factory.bin`. Pointers: `0x5374df` is a string's virtual address in
`dicpen.factory.bin`, and its file offset is the address minus `0x400000`. `DictionaryMainPage.qml:56` is a line under
`qrc:/sogou/qmls/pages/dictionary/`. The pages were extracted by name from the tree `qInitResources_sogou_qmls` (0x518168)
registers, at 0x5a9b78 tree, 0x5a75b0 names and 0x5563b0 data. `scripts/extract_official.py` finds the same pages by offset.

## 1. One SQLite file holds history, the word book and recordings

- Path on the pen: `/userdata/databases/dictpen-DATA.db` (0x5374df), opened at start (`dic.log` 15:38:31.886, "db opened!").
- Factory copy in `userdata_full.tar.gz`: 20,480 bytes, journal mode `delete`, `integrity_check` ok, zero rows in all three
  tables. The one scan in `dic.log` before the backup read no text (16:10:38, "final image is too small: 0").
- Tables, created when missing (`DataManager::initTables` 0x46b7c8): `history_table`, `words_table` and `record_table`
  (录重点). `history_table` columns: id, userId, display, content, description, createTime, lastModifyTime, extraIntParam1
  to 3, extraStrParam1 to 3. `words_table` has the same, plus `type` after userId and `wordId` and `uploadState` after createTime.

## 2. What one row holds

`%1` is the table and `%2` the user id. `extraIntParam1` to 3 are always -100 and `extraStrParam1` to 3 always empty.
- History (0x53719b, `DataManager::insertHistoryEntityFromLocal` 0x46d48c):
  `INSERT INTO %1 VALUES(null,'%2',:display,:content,:description,'%3','%4',-100,-100,-100,'','','')`
- Words (0x53723a, `insertWordEntityFromLocal` 0x46e990):
  `INSERT INTO %1 VALUES(null,'%2',%3,:display,:content,:desc,'%4',0,0,'%5',-100,-100,-100,'','','')`

| Column | What it holds | Evidence |
| --- | --- | --- |
| display | The scanned text, `dicData.origin`. For a starred word, the headword shown. | DictionaryMainPage.qml:53-56, EnWordItem.qml:158, EnWordItem.qml:293 |
| content, description | `content` is empty. `description` is the whole lookup result as one JSON string, or empty when the page stores no details. | DictionaryMainPage.qml:56, EnWordItem.qml:286-293 |
| createTime, lastModifyTime | Pen local time, `yyyy-MM-dd hh:mm:ss`. The second one is read a few instructions later. | 0x52eb3b, `HistoryManager::historyListItemAdd` 0x4436dc, `DataManager::lastModifyTime` 0x46c180 |
| userId | `tempUser` until a Sogou account login. | `dic.log` 15:38:31.856, 15:38:32.172 |
| type | Words only. 1 for `EnWordsManager`, 2 for `ZhWordsManager`. | 0x442dc0 `mov w0, #1`, 0x44ce08 `mov w0, #2` |
| wordId, uploadState | Words only. 0 and 0 at insert. The cloud id and 2 after a successful `glossary/add`. | 0x44ac20-0x44acec |

The definition and the pronunciation are inside `description`:
- Top level: `origin`, `language` (`en` or `zh`), `type`, `translation` (DictionaryMainPage.qml:43-99, `parseDescription` 0x46da0c).
  `type` is `word`, `wordGroup`, `sentence` or `wrongWord` for English, and `singleWord`, `nameWord`, `idiomWord`, `poetryWord`,
  `normalWord`, `poetry` or `sentence` for Chinese.
- `data[]`, each with `value` and `content[0]`. English content has `phonetic[]` (`type`, `text`, `filename`), `usual[]` (`pos`,
  `values[]`), `bilingual_example[]` and `exchange_info` (EnWordItem.qml:156-227). Chinese content has `phonetic[]` (`pinyin`,
  `shengdiao`, `zh_mean_info_list`) and `usual[]` (ZhSingleWordItem.qml:197-218).
- No audio is stored. The pen synthesizes a word when it plays it, `ttsManager.play(word, "en-US")` (PlayBtn.qml:40-54).
  `phonetic[].filename` is only assigned to `audioPath` (EnWordItem.qml:210). No page reads `audioPath` again.

## 3. History and word book are two tables with two rules

- Every successful lookup goes into history at once. `parseResult` calls `saveToHistory` before it shows the result and
  skips only an empty `origin` (DictionaryMainPage.qml:31-57). A repeated lookup adds a second row.
- A word enters the word book only when the child taps the star (FuncFavorBtn.qml:31-44, EnWordItem.qml:286-298). A second tap deletes the row.
- No row marks "added to the word book". The star is computed each time a result opens, from an exact match of `display`
  in `words_table` (EnWordItem.qml:282-284, `checkWordExistsByDisplay` 0x469c48, 0x5368b0).
- The pen keeps at most 30 history rows. Before an insert, when the count is above 29, the oldest row by `createTime` is
  deleted (0x443708-0x443734, `getAllHistoryNum` 0x468220, `getHistoryStartId` 0x46833c). Such a row is lost for good.
- For R5 the hub builds its word book from `history_table`, and it takes "starred on the pen" from a `words_table` row
  with the same `display`.

## 4. What leaves the pen

`ApiManager::updateServerHost` (0x450224) picks the host per API group. Groups `free`, `api` and `token` use `http://tr.teemo.cn`
(0x532cf0), or `http://test01.tr.teemo.cn` (0x532cd6) in test mode. Zhiyin uses `api.zhiyin.sogou.com:443` (0x532cbd). The other host
strings are `http://test01.iot.sogou.com/tr/wifi/test.do` (0x54019c), `https://api.zhiyin.sogou.com` (0x532d27), `https://account.sogou.com/`
(0x532d0c, `createCommonRequest`), `http://dict.thanos.sogou/free/asr/hot/words` (0x52fad7), and the same path on `dict.pre.thanos.sogou` (0x53d5a9).
Paths in the binary, 29 in all. Under `/api/secure/`: `glossary/add` 0x533cea, `glossary/batchAdd` 0x533d67, `glossary/delete` 0x533a4a,
`glossary/findAll` 0x533741, `record/callback` 0x533c83, `record/delete` 0x5339cd, `record/list` 0x533291, `record/pre/url` 0x5336c5,
`dubbing/score/add` 0x533b7d, `dubbing/score/summary` 0x533316. Under `/api/`: `config/language` 0x53352e, `dubbing/question` 0x533645,
`feedback/add` 0x533af4, `file/pre/url` 0x5334a4, `little/timo/qa` 0x5335b0, `little/timo/qa/config` 0x5331ef, `log/pull/config` 0x53341a,
`log/pull/upload` 0x533c06, `register/active` 0x5338bf, `register/bind` 0x53382b, `register/location` 0x533946, `tool/sample` 0x5333a8,
`token/zhiyin` 0x532f90, `upgrade/info` 0x5337b7. Others: `/free/common/pingAnother` 0x532ef0, `/free/common/time` 0x533179,
`/apis/mt/v1/translate_text` 0x533052, `/apis/tts/v1/synthesize` 0x533116, `/wss/asr/v1/streaming_recognize` 0x52fb03.
`requestPing` and `requestTime` use group `free`. The four `glossary` calls and `requestRecordList` use `token`. The last three paths
go to zhiyin. The group of the other paths was not read. The carved QML and JS hold no URL and no network call.

| Request | What it carries | When | Evidence |
| --- | --- | --- | --- |
| `/api/secure/glossary/add` | One starred word: `name`, `type`, `fileCreatedAt`, `description`, header `token`. | At the star tap and in `wordsListUpdate`, only while `GlobalManager::netAvailable()` is true. `glossary/batchAdd` (`batchParam`) has no caller that was found. | `requestWordsAdd` 0x4583ec, gate 0x44abb4-0x44abcc, `requestWordsBatchAdd` 0x458964 |
| `/free/common/pingAnother` | Ping lines as `log_data`: an event name, a timestamp, the battery level. | `AutoSleepManager::run` 0x4960c8 calls `tryPingServer` 0x49559c, for the files of past days. | `uploadPingDataItem` 0x48c440, `/data/ping` 0x53b8ea |
| Ping line `wordData` | One scanned text, in `word`. | The child taps the error-word button on a no-result page. | StitchBtn.qml:56-62, 0x48de54 |
| `/api/log/pull/upload` | A tar of `/userdata/log`, so every scanned text. | `FeedbackManager::logPull` 0x476d7c. Its caller was not found. | 0x5384f7 |

- No endpoint receives an ordinary lookup. Only `HistoryManager` functions read `history_table`, and no `ApiManager` calls them.
- The gateway cannot collect lookups by answering an API. It can collect starred words and reported error words, after
  `netAvailable()` is set (`InitManager::onNetAvailableChanged` 0x48855c).
- `dic.log` records each scan as it happens: `receive ocr result: <text> #final: true` (DictionaryMainPage.qml:220).
- The pen sets its clock from `GET /free/common/time` (`DevManager::startAutoSetTime` 0x4734e0, `settimeofday` 0x473770).

## 5. Per-child state in the backup

`oem` has none. All 157 entries of `p_oem.img` are dated 2020-05-26 to 2020-06-28 UTC, and `oem_scripts_and_sogou_etc.tar.gz` holds the
same files. `userdata_cfg_and_state.tar.gz` (270 bytes) holds only the Wi-Fi file below and an empty `system/lib`. The app's `/data`
paths show up under `/userdata` in the backup. Its `/sdcard` paths are on the sdcard partition, which no backup holds.

| Path on the pen | Bytes | What it is |
| --- | --- | --- |
| `/userdata/databases/dictpen-DATA.db` | 20,480 | History, word book and recordings (§1). |
| `/userdata/databases/dictpen-Cf.ini` | 119 | Settings in `QSettings` IniFormat (0x534c80, opened in 0x428c80). Keys present: `ActiveParam`, `Volume`, `WlanAddress`, `IsAdbOn`, `IsDebugServerOn`. |
| `/userdata/ping/20261213` | 159 | Usage events, one JSON line each: two `boot`, one `search_word`. |
| `/userdata/log/dic.log` | 528,006 | App log, 7,384 lines from two runs. Holds every scan. It also holds the serial number, a session token and the Wi-Fi address. |
| `/userdata/log/sgxserver/sgx` and three sibling logs, `/userdata/recovery/log` and `last_log` | 3,653, 2,653, 5,091, 2,048, 9,028, 9,048 | OCR, speech and TTS service logs. Recovery boot logs. |
| `/userdata/cfg/wpa_supplicant.conf` | 129 | Wi-Fi credentials. Keep it out of the hub. |
| `/userdata/bin/dnsmasq.conf`, `/userdata/databases/headers/`, `/userdata/tmp/spoken_files/` | 101, 0, 0 | Hotspot DNS. Per-account headers (0x531db6). Dubbing recordings (0x53b4dd). |

## 6. Recommendation: the pen ships the database

Choose **(b) with a timer, run by `/userdata/system/dicpen`**. The wrapper copies `dictpen-DATA.db`, with its `-journal` when one exists, and
pushes it to the hub with `busybox tftp -p`, the way `tools/backup_tr205.sh` moves bytes. It does so at three moments: when it enters wand mode
(dicpen:134-139), when it leaves stock mode (dicpen:255-259), and from its stock-mode loop (dicpen:225-253) whenever the file changed and the pen has been idle for a minute.
The hub merges rows by table and id into its own store, never deletes, and the backend reads that store.

| Design | Risks |
| --- | --- |
| (a) Answer a reporting API at the gateway | It sees starred words and reported error words only. Both need `netAvailable()` and a reply the app accepts. It fails "every looked-up word". |
| (b) Sync in wand mode only | A stock session longer than 30 lookups loses rows before the first sync. A lookup shows in the backend only after the child returns to the function list or reboots. The wand protocol has no file transfer, so a second channel is needed in any case. |
| (b) plus the stock-mode timer | It reads a file the stock app may be writing. Ship the journal, let the hub roll it back on a copy, and reject a snapshot that fails `integrity_check`. It uses Wi-Fi while the dictionary runs, so push only when idle and keep a push under a second. A bug there would reach the dictionary supervisor, so run the sync in a background subshell. |
| (c) Tail `dic.log` for scans | Text and a time without year, and no definition. Log rotation was not checked. Keep it as a fallback. |
| (c) Insert starred rows into `words_table` from outside | A second writer to the app's database. It also needs a SQLite tool on the pen, and none was seen. |

### The experiment on the real pen

One batch, in stock mode. Look up `apple`, `banana` and `cat`, and tap the star on `apple`. Without leaving stock mode, copy
`/userdata/databases/dictpen-DATA.db` and any `dictpen-DATA.db-journal` to `/mnt/sdcard/tr205_bak/`, pull them over tftp, and run `python3 -I
scripts/wordbook_probe.py` on the copy. Then look up 30 more words and repeat the copy. In the same batch read `which curl wget nc tftp sqlite3 python3`.
The design is confirmed when the first copy prints three history rows with those words, times within seconds of the real clock,
`parsed.language` `en`, and one `words` row for `apple` with `type` 1. The second copy must print 30 history rows and no `apple`.
If the first copy prints no history row, fall back to tailing `dic.log`.

### The probe

`scripts/wordbook_probe.py` opens a copy read-only and prints one JSON object per row. On the untouched factory file it prints nothing
on stdout and `history_table: 0 rows, words_table: 0 rows` on stderr. A copy with six rows inserted through the two statements of §2 prints
six lines: history `apple`, `How are you`, `苹果`, and words `apple` type 1, `苹果` type 2, `give up` type 1 with an empty `description`. Its first line, shortened:

```
{"id": 1, "userId": "tempUser", "display": "apple", "content": "", "description": "{\"origin\": \"apple\", ...}", "createTime": "2026-12-13 16:10:38", "lastModifyTime": "2026-12-13 16:10:38", "table": "history", "in_wordbook": true, "parsed": {"language": "en", "kind": "word", "translation": "n. 苹果", "meanings": [{"pos": "n", "value": "苹果"}], "phonetic": [{"type": "usa", "text": "ˈæpl", "filename": "apple_usa.mp3"}, {"type": "uk", "text": "ˈæp.əl", "filename": "apple_uk.mp3"}]}}
```

The `description` JSON in that copy was written by hand from the keys in §2, not captured from the pen. `ruff check` and `ruff format --check` pass.

## Measured on the live pen (2026-12-13, 23:02, read-only)

The database was copied to the dev Mac over Wi-Fi with `curl --data-binary @…` to `tools/pull_server.py`;
nothing was written on the pen. The copy is 90,112 bytes with sha256 `a98227c7…`, and `scripts/wordbook_probe.py`
prints all ten rows of it.

- `history_table` had ten real rows, written at 22:17:11 to 22:19:13 by the first session's test scans. `words_table`
  and `record_table` had none. So real rows exist and the column meanings of §2 hold.
- A real `description` has the keys of §2. A Chinese text gives `type: "sentence"` or `"normalWord"`, `language: "zh"`
  and a `translation` in English, for example 糖猫词典笔 → "Sugar cat dictionary pen", with a `single_zh_char` entry
  per character (strokes, radical, pinyin). An English text with no dictionary hit gives `content: []` and a
  `translation` equal to the text. A proper English word was not among the ten; its `usual[]` and `phonetic[]` still
  wait for a real scan.
- `createTime` is the pen's local time and was right: the pen's clock and the dev Mac's agreed to within a minute at
  23:35, with the Sogou time server dead. No `-journal` existed while the app ran.
- Tools on the pen: `sqlite3` 3.21.0 with the JSON1 functions, `curl` 7.58.0 built with c-ares, `busybox wget` 1.27.2
  (GET only, no `--post-file`), `curl`'s `--resolve` is ignored by that build. No `python`, `jq` or `sendevent`.
- `curl` on the pen resolves even a plain address through the router, and on this night that failed for stretches of
  one to two minutes at a time, while `wget` to the same address succeeded 60 times in 60.

So the sync is built as `pen-scripts/sync_lookups.sh`, started once a minute from both supervise loops of the wrapper
by `pen-scripts/housekeeping.sh`. It copies the database (and its `-journal` when one exists) to RAM, has SQLite itself
build one JSON document per batch of 50 rows with `json_object` and `json_group_array`, and POSTs it to the hub's
`/api/pen/lookups`. The cursor is the last id the hub accepted. Once a minute is needed because the pen keeps only
30 history rows. What is not built that way: the starred words of `words_table`, which the hub does not carry yet.

## UNCONFIRMED

- A real English word with a dictionary hit, to see its `usual[]` and `phonetic[]`, and a real Chinese sentence. The
  experiment above still has to be run by someone who can hold the pen over printed text.
- What the pen does with the gateway's catch-all answer for `/free/common/time`, and whether its clock survives a power-off
  without that request. A wrong clock puts a wrong `createTime` in every row.
- The HTTP method and full body of `glossary/add`, `batchAdd` and `pingAnother`, whether `glossary/add` is sent for `tempUser`
  with no token, and what triggers `requestWordsBatchAdd` and `FeedbackManager::logPull`.
- How `/data` maps to `/userdata`. The mapping is on the rootfs, which no backup holds. What `/mnt/sdcard/tempUser`,
  `/mnt/sdcard/export` and `phonetic[].filename` point to.
- Whether the stock app exits cleanly on the wrapper's `kill` and leaves no `-journal`. Whether `dic.log` rotates. The default of `AutoVoice`.
