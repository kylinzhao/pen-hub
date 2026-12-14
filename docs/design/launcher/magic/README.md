# Magic-school launcher prototypes

Throwaway looks for the pen's home screen, a list of nine items in this order: 查词典, 对话翻译, 识图朗读, AI 聊天, 语音速记, 朗读, 生词本,
历史记录, 设置. The owner picks one, and it is rebuilt in Qt 5.9 QML. Nothing here ships. Each screen is one HTML file with
inline SVG and CSS only. Open `index.html` to see each screen at 320×170 and at 3x, and the wait screen moving.
`comparison.png` shows the three home screens at 3x, side by side. The factory home button is 96×64. The pen was not
touched, so the panel's size is unknown and targets are in pixels.

| File | What it is | Tap targets in px | PNG layers the QML build needs |
| --- | --- | --- | --- |
| `v1-home` | Parchment scroll. A red wax seal is 查词典. The other eight are a two-column list with ink icons. | Seal 92×96. Eight cells 98×36. | Parchment with its rolls. The seal, 88×88. Eight icons, 22×22. Owl and star chart can sit in the background. |
| `v2-home` | Castle at night. The lit gate is 查词典. The other eight are lit windows, two tall ones and six in two rows. | Gate 130×82. Two windows 95×82. Six 130×44 or 95×44. | The castle with unlit windows. One lit-window picture per size. A brighter copy of each for the pressed state. |
| `v3-home` | Potion shelf. A big flask is 查词典. Seven bottles stand on three shelves, each above a name plate. | Flask 130×82. Two bottles 95×82. Six 130×44 or 95×44. | The wall and the shelves. Eight bottles. The plates can be a QML Rectangle. |

## Legible at 1x

I looked at each 320×170 render with every pixel blown up to a 4×4 block, and measured each label with `measure.py`.
Legible in all three are the nine labels, the clock digits at 11 px, and the Wi-Fi and battery marks. The labels are
Noto Sans SC Bold at 16 px, with ink 15 to 16 px tall and 63 to 64 px wide for four characters. The hero label is
21 px in V1, 20 px in V2 and 18 px in V3. Contrast of ink against its ground is 6.7:1 to 10.4:1 in V1, 12.8:1 to
15.5:1 in V2, and 11.6:1 to 12.0:1 in V3.

Every text a child must read is legible at 1x. The decorations do not survive it. The V1 icons are 22 px, and two of
them are hard to recognise. The V2 owl is 14×17 px and its stars are single pixels. The six lower V3 bottles are about
26×20 px, and all V2 windows look alike, so the labels alone tell the items apart in both. The renders use PingFang
SC, the fallback, because this Mac has no Noto Sans SC. Character widths match. Stroke weight may differ on the pen.

## The wait screen

`v2-thinking` shows 思考中 for V2 after the child taps AI 聊天. An owl with a letter flies along a thin track from left to
right in 8 s, then hovers at the right until the answer replaces the screen. Hermes took 6 s to its first streamed
word and 9 s to a whole answer. Stars twinkle, dots blink, wings flap. `v2-thinking-frames.png` shows 1.0, 4.5 and
8.0 s. In QML it needs the owl in two poses, a Rectangle that widens, opacity animations, and live text.

## Recommendation

Build V2, the castle. It has the highest contrast, the largest 查词典 target, the largest cells, the fewest PNG layers,
and a wait screen that fits it. Its weakness is the 5 to 13 px strip of sky. V3 is the playful alternative. V1 reads
as a school handout and has the smallest targets. To render again, run `./render.sh`. It needs Chrome and takes about
20 s. `v2-thinking.html#t10`, `#t45` and `#t80` show still frames. Without a fragment the page animates.
