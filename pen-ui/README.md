# pen-ui

The home screen of the pen: a function list of our own in the V2 Castle-at-Night magic-school
theme. It is `Main.qml` plus 1x PNG layers in `assets/` (rendered from `art/*.svg` by
`scripts/build_magic_assets.py`), laid out for the 320 by 170 canvas of Qt 5.9.4. On the pen
`qmlscene --fullscreen Main.qml` runs it from `/userdata/vibewand`, errors go to `qmlscene.log`,
and the wrapper restarts it when it exits. It imports `QtQuick 2.7` and `QtWebSockets 1.0`.

## Screens

| Screen | What it shows | What it sends |
| --- | --- | --- |
| Home | The castle at night (`assets/castle-bg.png`): the lit gate is 查词典, a 130×82 hit box, and eight lit windows are the rest, two 95×82 and six 130×44 or 95×44. The labels are live text under each window. A held item glows gold. | 查词典 and 对话翻译 send `switch_stock`. The other seven open their page. |
| Status strip | Top right on every page but the three list pages, where 上一页 and 下一页 need the room: the clock, the Wi-Fi mark with a dot that is lit while the hub is connected, and the battery with its percentage. | Nothing. |
| AI 聊天 | A headline, the answer in a stone card, and a full-width hold button. While the hub thinks, the night sky (`assets/thinking-bg.png`) with twinkling stars, `思考中` and its dots, 猫头鹰送信中, and an owl carrying a letter along a star trail in 8 seconds. | Press sends `ptt_down` with mode `agent_chat`. Release or cancel sends `ptt_up`. |
| 语音速记 | The same page with its own title and prompt. | The same, with mode `code_input`. |
| 识图朗读 | One instruction, status line, read-text card, and one golden button. | The button sends `switch_conversation` with id `launcher:capture`. |
| 生词本, 历史记录 | Four stone-framed rows of title and sub, the pager line, 上一页 and 下一页. | `switch_conversation` for a page, and for a tapped row. |
| 设置 | 亮度 and 音量 steppers, the Wi-Fi name and address, 电量, and the way back from the factory screen. | `set_brightness` and `set_volume`. |

The factory app takes no launch argument, so 对话翻译 opens the factory home page, the
same as 查词典 does.

## How it reads the daemon

The UI talks to `vibewandd` on `ws://127.0.0.1:18765`, as the upstream HUD does. It reads
`connected`, `battery`, `volume`, `brightness_pct`, `wifi_ssid`, `wifi_ip`, `mode`,
`status`, `focus`, `last_text`, `conversations`, `recording`, `rms` and `rec_ms` from
`hud_snapshot` and `rms`, and reconnects every 1.2 seconds when the socket closes.

- After a `switch_conversation` the daemon writes the headline `正在切换对话...` until the
  hub answers (`main.rs:1710` in vibe-coding-wand). The UI reads the departure of that line
  as the answer.
- With no hub, which is `connected` false in the snapshot, every page says `没连上服务器`
  in place of that headline.
- With no answer for 8 seconds, the page says `服务器没有回应`.
- `focus` and `last_text` are shared by every function. The talk pages show them only after
  a recording has started in their own mode, so the pager line of 生词本 never shows up
  under AI 聊天.
- While `status` is `running` after a question, AI 聊天 is the night sky with `思考中` and an
  owl that carries a letter across it in 8 seconds, then hovers at the right until the answer
  replaces the screen. 返回 stays at the top left. The line under the title reads
  猫头鹰送信中 for three seconds, then changes every three seconds: 正在认真想, 马上就好,
  再等一小会儿, 这个问题要想久一点. The owl's clock runs only while it flies.
- 语音速记 waits under 正在记下来 with three dots, and 识图朗读 under 正在看，请拿稳.

## What it expects from the hub

| Request | Answer |
| --- | --- |
| `switch_conversation` with `launcher:words:<page>` or `launcher:history:<page>` | A `state` with `focus`, `conversations` (up to four of `id`, `title`, `sub`) and `last_text` of the form `第 a/b 页`. |
| `switch_conversation` with the `id` and `title` of a row | The pen speaks the item. |
| `switch_conversation` with `launcher:capture` and title `识图朗读` | A `state` with `focus` `正在看，请拿稳`, then a `state` with `focus` `我读到的是` and `last_text`, or `focus` `没有看清，再拍一次`. |

The second page of a list and later ones are requested as `<list>:<page>`, for example
`launcher:words:2`. Only the first page is named in the protocol, so the hub has to accept
that form.

The capture page ignores presses from one press until one of the two end states has
arrived. It shows `last_text` only while `focus` is `我读到的是`.

## Check it without the pen

The Mac has no Qt. These checks install nothing system-wide. `uv run pytest` runs
`tests/test_pen_ui.py`, which includes `qml_syntax_check.sh`.

```sh
python3 scripts/build_magic_assets.py --check
PEN_UI_UPSTREAM=<path to vibe-coding-wand>/pen-ui/Main.qml scripts/qml_syntax_check.sh \
  pen-ui/Main.qml <path to vibe-coding-wand>/pen-ui/PetAvatar.qml
uv run --with PySide6 scripts/qml_render.py /tmp/pen-ui-shots
```

- `build_magic_assets.py --check` renders `art/*.svg` again and fails when a PNG in `assets/`
  is not what its SVG renders to. It needs Chrome. Without `--check` it writes the PNGs.
- `qml_syntax_check.sh` needs Node 22, a C compiler and, once, GitHub. The first run downloads
  tree-sitter 0.27.2 and the tree-sitter-qmljs grammar 0.3.1 into `/tmp/pen-ui-tree-sitter`
  and compiles the grammar there. On this network the first run took 3 minutes, almost all of
  it the download of the parser binary. Later runs take under a second. Delete that directory
  to start over. With no arguments the script checks `pen-ui/Main.qml`.
- `qml_render.py` opens `Main.qml` in Qt 6 on this Mac, off screen, with a stand-in for the
  daemon, and writes one PNG per state: home, home with 查词典 held down, chat-idle,
  chat-answer, chat-listening, chat-thinking at 1.0, 4.5 and 8.0 s, memo, capture,
  capture-busy, read, words, settings. It fails on any Qt warning except the pen's fonts
  being absent. `setDemoState(state, owlMs)` in `Main.qml` is what puts the page in each
  state and stops its clocks. It is Qt 6 and the fonts of macOS, so it shows layout and
  run-time errors, not the pen's pixels.
- `tests/test_pen_ui.py` holds the rest: the two imports, the eight home hit boxes, that no
  label is baked into the art, the shape and the size of every PNG, that `Main.qml` loads
  exactly the pictures in `assets/`, that the batch holds exactly what `pen-ui/` holds, and
  that the rollback names every picture the batch installs and none of the upstream ones.

The first file given to `qml_syntax_check.sh` gets every check. Each further file gets only
the syntax check, so pass files that already run on the pen as controls. On every run the
script:

1. Parses with tree-sitter and fails on any ERROR or MISSING node.
2. Breaks the target in six ways and fails if the parser does not report each break.
3. Fails on a character in a string literal that the pen font does not have.
4. Fails when a picture named in `Qt.resolvedUrl("assets/...")` is not beside the file.
5. Fails on `let`, `const`, an arrow function or a template literal. The pen's Qt 5.9.4 runs
   ES5 only.
6. Fails on a timer that runs at rest. Only the socket's retry and the clock may, so the
   screen costs nothing while nothing happens.
7. Fails when the file is over 60 KB. The pen receives it over Wi-Fi tftp at about 95 KB/s.
8. Takes the functions out of `Main.qml` and runs them against a fake daemon: scripted
   snapshots for each screen, with no hub, with no answer, with a late answer, and the owl's
   flight from its start to its hover.
9. With `PEN_UI_UPSTREAM` set, lists the types, bindings and constants that the upstream
   HUD does not use.

None of these sees the pen. That is what `tools/pen_batch.sh check launcher-2` is for: it
puts the batch in the pen's RAM, runs it there under `qmlscene` on the software renderer,
and fails when the log holds an error or a warning. After it, `tools/pen_render.sh` takes a
picture from the pen itself.

## The art

`assets/` holds eight PNGs at the panel's size, 39 KB in all. `art/` holds the SVG each one
is rendered from. To change the art, edit the SVG and run `python3 scripts/build_magic_assets.py`.

| File | Size | What it is |
| --- | --- | --- |
| `castle-bg.png` | 320×170 | The home screen: sky, moon, castle with its lit gate and eight lit windows. No label and no status. |
| `thinking-bg.png` | 320×170 | The wait for an answer: sky, moon, the castle as a silhouette. |
| `stars-1.png`, `stars-2.png`, `stars-3.png` | 320×170, alpha | Three sheets of stars over the wait. Each fades in and out on its own beat. |
| `owl-up.png`, `owl-dn.png` | 28×28, alpha | The owl with its letter, wings up and wings down. The centre of its body is the point (14, 12). |
| `wifi.png` | 15×13, alpha | The Wi-Fi mark of the status strip. |

No text is in the art. The eight labels are `Text` with `Text.Outline` in `#0a0d22`, as the
prototype draws them. The pressed state of a home item is a translucent gold `Rectangle`
over its hit box.

The clock of the status strip is the pen's own time, read every 15 seconds.

## Not confirmed on the pen

Batch launcher-1 runs on the pen and it was checked by its pre-flight. Batch launcher-2 has
not run on the pen yet. The upstream HUD does not use these, so the pre-flight and the first
picture have to confirm each one:

- `Text.style` with `Text.Outline`, on the eight home labels and on 思考中. If the pen's Qt
  draws no outline, the labels stay legible: they are gold on dark stone.
- `Image` in this screen. The upstream HUD shows its pet from PNGs the same way, from
  `assets/` beside the QML file, so the path is known to work. What is new is that they
  are read through `Qt.resolvedUrl`.
- A `Rectangle` with a `gradient`, behind every page but home.
- `Date` and `Qt.formatDateTime`, for the clock. Whether the pen's clock is right has not
  been looked at.
- `Text.Wrap`. The upstream HUD uses `Text.WrapAnywhere`.
- `Text.lineHeightMode` with `Text.FixedHeight`. It fixes the line height at 17 px for
  14 px text.
- `visible` on an `Item`. The upstream HUD sets it on Rectangle, Text, Row and Column.
- In JavaScript: a regular expression with `exec()`, `parseInt()`, and `Math.floor()`.

The line heights assume that Noto Sans SC has an ascent of 1.16 em and a descent of 0.29 em.
The pictures in `docs/design/launcher/magic` were made with PingFang SC. The character widths
match. The stroke weight may differ on the pen.

## Restyle

The colours and the named sizes are the block at the top of `Main.qml` that starts with
`colBg`. The hit boxes of the home items are the `homeItems` table. The other numbers in the
page layouts are positions and sizes. The functions and the lines of the hub protocol stay
as they are.
