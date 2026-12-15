# ui_preview

A picture of the home screen before anything reaches the pen's flash.

```sh
PEN_HUB_PROXY=http://127.0.0.1:7897 tools/ui_preview/fonts.sh      # once: the pen's fonts
tools/ui_preview/render_mac.sh night 0 /tmp/home.png               # Qt 6 on this Mac, 4 s
tools/ui_preview/render_pen.sh night 1 /tmp/home-p2.png dict       # the pen's own Qt 5.9.4
```

The arguments are a look (`night`, `glass`, `letter`: the folders of
`pen-ui/assets/spells/`), a page (0 or 1) and, for a pressed tile, its key:
`dict` on the first page, `RecorderPage.qml` on the second. Each writes the
320×170 picture and a copy blown up four times (`*-4x.png`), every pixel a
block, to judge a line or a letter.

`prepare.py` stages what the grabber (`Shot.qml`) loads: a copy of
`pen-unified/CastleHome.qml` and its `Spell*` parts whose stock `qrc:` imports
point at `stubs/`, singletons made of plain QML with the stock names; the two
the stock app hands over by lowercase names (`globalManager`, `wifiManager`)
become properties of the page's root. `assets` is a link to `pen-ui/assets`, so
the page's `../assets/...` resolve as they do on the pen.

On the Mac (`render.py`) the two CJK families the pen lists under other names
are renamed, and the same designs, fetched by `fonts.sh` into
`~/.cache/pen-hub/fonts`, are registered. The pen has other rasteriser settings
and the Latin face Gilroy, which the Mac lacks: `render_mac.sh` shows layout and
errors in seconds; `render_pen.sh` is the truth, from the pen's RAM over the
cable (each file pushed on its own under 49 KB, the picture pulled back in
32 KB pieces and turned right side up), and waits while another adb client runs.
