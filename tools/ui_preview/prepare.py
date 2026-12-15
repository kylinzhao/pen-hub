#!/usr/bin/env python3
"""Stage the home screen for a preview, on this Mac or on the pen.

    tools/ui_preview/prepare.py BUILD_DIR [--fonts mac]

BUILD_DIR holds what the grabber (Shot.qml) loads: a copy of
pen-unified/CastleHome.qml and its parts (HomeTile.qml, SpellLook.js) in unified/ whose stock `qrc:`
imports point at stubs/ (singletons with the stock names, made of plain QML),
the stubs themselves, Shot.qml and a go.qml. `assets` is a link to pen-ui/assets, so the
page's `../assets/...` resolve as they do on the pen. With `--fonts mac` the
two families the pen has under other names are renamed for a Mac that holds the
same designs in FONT_DIR (see fonts.sh).
"""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
QML = ROOT / "pen-unified" / "CastleHome.qml"
STOCK_IMPORT = re.compile(r'^import "qrc:[^"]*"\n', re.M)
# The pen's family -> the same design's name on a Mac.
MAC_FAMILIES = {"Noto Serif KR": "Noto Serif SC"}


def patched(text: str, mac: bool) -> str:
    """The page as the harness can load it: stubs in place of the stock singletons.

    The stock app hands the page its context objects and singletons by lowercase
    names (globalManager, wifiManager). A directory import cannot declare those,
    so they become properties of the page's root.
    """
    text = STOCK_IMPORT.sub('import "../stubs"\n', text)
    text = text.replace("wifiManager.connectSsid", "home.harnessSsid")
    text = text.replace(
        "    id: home\n",
        "    id: home\n"
        '    property string harnessSsid: "test1"\n'
        "    property QtObject globalManager: QtObject {\n"
        '        property string curTime: "08:00"\n'
        "        property int batPercent: 80\n"
        "        property bool netAvailable: false\n"
        "    }\n",
        1,
    )
    if mac:
        for pen, mac_name in MAC_FAMILIES.items():
            text = text.replace(f'"{pen}"', f'"{mac_name}"')
        # The melody is not played on a Mac: every render would sound it, and the
        # Qt 6 wheel here has no QtMultimedia. The element goes; its place stays noted.
        text = text.replace("import QtMultimedia 5.9\n", "")
        text = text.replace(
            'Component.onCompleted: chime.play()',
            'Component.onCompleted: console.log("ui_preview: the melody would play")',
        )
        text = text.replace(
            'Audio {\n        id: chime\n        source: Qt.resolvedUrl("../assets/boot-chime.mp3")\n    }',
            'Item {\n        id: chime\n    }',
        )
    return text


def stage(build: Path, mac: bool) -> None:
    if build.exists():
        shutil.rmtree(build)
    (build / "unified").mkdir(parents=True)
    shutil.copytree(HERE / "stubs", build / "stubs")
    shutil.copy2(HERE / "Shot.qml", build / "Shot.qml")
    (build / "assets").symlink_to(ROOT / "pen-ui" / "assets")
    (build / "unified" / "CastleHome.qml").write_text(patched(QML.read_text(), mac), "utf-8")
    for part in sorted((ROOT / "pen-unified").glob("HomeTile.qml")) + sorted((ROOT / "pen-unified").glob("Spell*")):
        text = part.read_text("utf-8")
        if mac:
            for pen, mac_name in MAC_FAMILIES.items():
                text = text.replace(f'"{pen}"', f'"{mac_name}"')
        (build / "unified" / part.name).write_text(text, "utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("build", type=Path)
    parser.add_argument("--fonts", choices=("pen", "mac"), default="pen")
    args = parser.parse_args()
    stage(args.build, args.fonts == "mac")
    print(f"staged {args.build}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
