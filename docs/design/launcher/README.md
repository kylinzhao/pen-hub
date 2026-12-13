# Launcher mockups

Mockups of the function list that is the pen's home screen. The owner chose
a launcher of our own over the factory home page on 2026-12-13, and asked for
a design with Harry Potter elements. **The look here is a layout reference
only.** The art is still to be designed: two or three magic-school prototypes
get shown to the owner before anything is built. The requirement is
`docs/brief.md` sections 2, 3 and 8; the facts are in
`docs/research/wand-protocol.md` section 11.

`comparison.png` shows all four at the pen's canvas, 320×170. The list
follows the requirement: it is a dictionary pen for a child first, so
查词典, 翻译 come first, then AI 聊天. Nothing is marked as a factory
function; the owner asked for no such marking.

| | What it is |
| --- | --- |
| A | Three big icons a page, swipe for the next page (first page shown) |
| B | A two-column list: all eight functions on one screen |
| C | A one-column list that scrolls |
| D | The function page after picking AI 聊天, the same for any list style |

Each has an HTML source next to it. To re-render one at three times the size:

```sh
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new \
  --disable-gpu --hide-scrollbars --force-device-scale-factor=3 \
  --window-size=320,170 --screenshot=b-two-column-list.png b-two-column-list.html
```

The icons in `icons/` are the official ones, carved from the owner's own
backup of the factory app. They are Sogou's: use them on that pen only, and
keep them out of anything published.
