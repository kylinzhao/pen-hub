# pen-ui

The home screen of the pen: a function list of our own. It is one file, `Main.qml`, laid
out for the 320 by 170 canvas of Qt 5.9.4. On the pen `qmlscene --fullscreen Main.qml` runs
it from this directory, errors go to `qmlscene.log`, and the wrapper restarts it when it
exits. It imports `QtQuick 2.7` and `QtWebSockets 1.0`.

## Screens

| Screen | What it shows | What it sends |
| --- | --- | --- |
| Home | Nine tiles on a 4 by 3 grid. 查词典 comes first and covers four cells. | 查词典 and 对话翻译 send `switch_stock`. The other seven open their page. |
| AI 聊天 | A headline, a wrapped answer, and a full-width hold button. | Press sends `ptt_down` with mode `agent_chat`. Release or cancel sends `ptt_up`. |
| 语音速记 | The same page with its own title and prompt. | The same, with mode `code_input`. |
| 识图朗读 | One instruction, one button, and the line last read. | The button sends `switch_conversation` with id `launcher:capture`. |
| 朗读, 生词本, 历史记录 | Four rows of title and sub, the pager line, 上一页 and 下一页. | `switch_conversation` for a page, and for a tapped row. |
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
- The talk pages show `思考中` while `status` is `running`. On AI 聊天 a caption under it
  changes every three seconds: 正在认真想, 马上就好, 再等一小会儿, 这个问题要想久一点.

## What it expects from the hub

| Request | Answer |
| --- | --- |
| `switch_conversation` with `launcher:read`, `launcher:words:<page>` or `launcher:history:<page>` | A `state` with `focus`, `conversations` (up to four of `id`, `title`, `sub`) and `last_text` of the form `第 a/b 页`. |
| `switch_conversation` with the `id` and `title` of a row | The pen speaks the item. |
| `switch_conversation` with `launcher:capture` and title `识图朗读` | A `state` with `focus` `正在看，请拿稳`, then a `state` with `focus` `我读到的是` and `last_text`, or `focus` `没有看清，再拍一次`. |

The second page of 朗读 and later ones are requested as `launcher:read:<page>`. Only the
first page is named in the protocol, so the hub has to accept that form.

The capture page ignores presses from one press until one of the two end states has
arrived. It shows `last_text` only while `focus` is `我读到的是`.

## Check it without the pen

The Mac has no QML tooling. This check installs nothing system-wide.

```sh
PEN_UI_UPSTREAM=<path to vibe-coding-wand>/pen-ui/Main.qml scripts/qml_syntax_check.sh \
  pen-ui/Main.qml <path to vibe-coding-wand>/pen-ui/PetAvatar.qml
```

The first run downloads tree-sitter 0.27.2 and the tree-sitter-qmljs grammar 0.3.1 into
`/tmp/pen-ui-tree-sitter` and compiles the grammar there. It needs Node 22, a C compiler,
and GitHub once. On this network the first run took 3 minutes, almost all of it the
download of the parser binary. Later runs take under a second. Delete that directory to
start over. With no arguments the script checks `pen-ui/Main.qml`.

The first file gets every check. Each further file gets only the syntax check, so pass
files that already run on the pen as controls. On every run the script:

1. Parses with tree-sitter and fails on any ERROR or MISSING node.
2. Breaks the target in six ways and fails if the parser does not report each break.
3. Fails on a character in a string literal that the pen font does not have.
4. Fails when the file is over 60 KB. The pen receives it over Wi-Fi tftp at about 95 KB/s.
5. Takes the functions out of `Main.qml` and runs them against a fake daemon: scripted
   snapshots for each screen, with no hub, with no answer, and with a late answer.
6. With `PEN_UI_UPSTREAM` set, lists the types, bindings and constants that the upstream
   HUD does not use.

The check cannot see bindings, pixels, or the WebSocket. Only the pre-flight on the pen
can confirm those.

## Not confirmed on the pen

The upstream HUD does not use these, so the pre-flight has to confirm each one.

- `Text.Wrap`. The upstream HUD uses `Text.WrapAnywhere`.
- `Text.lineHeightMode` with `Text.FixedHeight`. It fixes the line height at 17 px for
  14 px text.
- `visible` on an `Item`. The upstream HUD sets it on Rectangle, Text, Row and Column.
- In JavaScript: a regular expression with `exec()`, `parseInt()`, and `Math.floor()`.

The rest was never seen rendered either. The line heights assume that Noto Sans SC has an
ascent of 1.16 em and a descent of 0.29 em.

## Restyle

The magic-school look changes colours, sizes and the background. The colours and the
named sizes are the block at the top of `Main.qml` that starts with `colBg`. The other
numbers in the page layouts are positions and sizes. The tables, the functions and the
lines of the hub protocol stay as they are.
