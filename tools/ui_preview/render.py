"""Draw the home screen with Qt 6 on this Mac: tools/ui_preview/render_mac.sh runs it.

    uv run --offline --with pyside6-essentials --with pillow python tools/ui_preview/render.py \
        BUILD LOOK PAGE OUT.png [LIT]

BUILD is what prepare.py staged, LOOK one look of CastleHome.qml, PAGE 0 or 1,
LIT the key of the tile shown pressed (optional). OUT.png is the 320 by 170
screen; OUT-4x.png is the same pixels blown up four times, to judge them.
The pen has Qt 5.9.4 and its own rasteriser, so this shows layout and errors;
render_pen.sh shows the pen's pixels. The pen's fonts, fetched by fonts.sh, are
registered from FONT_DIR so the text is the pen's.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"

from PySide6.QtCore import QSize, QUrl, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication, QFontDatabase  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402

FONT_DIR = Path(os.environ.get("FONT_DIR", Path.home() / ".cache" / "pen-hub" / "fonts"))

build, page, out = Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3])
lit = f"; loader.item.lit = '{sys.argv[4]}'" if len(sys.argv) > 4 else ""
which = sys.argv[5] if len(sys.argv) > 5 else "CastleHome.qml"
setup = f"loader.item.page = {page}{lit}"
if which != "CastleHome.qml":
    setup = ""  # another page has no page to turn and no tile to light
out = out.resolve()

app = QGuiApplication(sys.argv)
for font in sorted(FONT_DIR.glob("*.otf")):
    QFontDatabase.addApplicationFont(str(font))

go = build / "go.qml"
go.write_text(
    'import QtQuick 2.7\n\nShot { page: "unified/' + which + '"; '
    f'setup: "{setup}"; '
    f'saveTo: "{out}" }}\n',
    "utf-8",
)
view = QQuickView()
view.resize(QSize(320, 170))
view.setSource(QUrl.fromLocalFile(str(go)))
view.show()
QTimer.singleShot(4000, app.quit)
app.exec()
view.close()
if not out.is_file():
    sys.exit("render.py: no picture came out")
print(f"saved {out} ({out.stat().st_size} bytes)")
