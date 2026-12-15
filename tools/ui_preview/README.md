# ui_preview

A picture of the home screen before anything reaches the pen's flash.

```sh
PEN_HUB_PROXY=http://127.0.0.1:7897 tools/ui_preview/fonts.sh   # once: the pen's fonts
tools/ui_preview/render_mac.sh 0 /tmp/home.png                   # Qt 6 on this Mac
tools/ui_preview/render_pen.sh 1 /tmp/home-p2.png RecorderPage.qml  # the pen's own Qt 5.9.4
tools/ui_preview/chime_pen.sh                                   # the home's melody, from RAM
```

The arguments are a page (0 or 1) and, for a pressed tile, its key: `dict`
on the first page, `RecorderPage.qml` on the second. Each writes the 320×170
picture and a copy blown up four times (`*-4x.png`), every pixel a block, to
judge a line or a letter. On the pen a file already staged with the same
bytes is not pushed again, so a second picture takes seconds.
`scripts/build_home_art.py` draws the art the page loads (and bakes the names
with the SemiBold font); `--check` tells whether the PNGs are what it draws.

`prepare.py` stages what the grabber (`Shot.qml`) loads: a copy of
`pen-unified/CastleHome.qml` and its `Spell*` parts whose stock `qrc:` imports
point at `stubs/`, singletons made of plain QML with the stock names; the two
the stock app hands over by lowercase names (`globalManager`, `wifiManager`)
become properties of the page's root. `assets` is a link to `pen-ui/assets`, so
the page's `../assets/...` resolve as they do on the pen (`assets/home/`, `assets/boot-chime.mp3`).

On the Mac (`render.py`) the family the pen lists under another name is
renamed, the melody is not played and its `Audio` element becomes an empty Item
(the Qt 6 wheel here has no QtMultimedia), and the same designs, fetched by `fonts.sh` into
`~/.cache/pen-hub/fonts`, are registered. The pen has other rasteriser settings
and the Latin face Gilroy, which the Mac lacks: `render_mac.sh` shows layout and
errors in seconds; `render_pen.sh` is the truth, from the pen's RAM over the
cable (each file pushed on its own under 49 KB, the picture pulled back in
32 KB pieces and turned right side up), and waits while another adb client runs.
