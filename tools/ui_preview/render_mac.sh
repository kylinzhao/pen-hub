#!/bin/bash
# tools/ui_preview/render_mac.sh LOOK PAGE OUT.png [LIT]
#
# The home screen, page 0 or 1, drawn by Qt 6 on this Mac with the pen's fonts:
# prepare.py stages the page and render.py draws it. LIT is the key of a tile
# to show pressed. OUT-4x.png is the same pixels four times as large. The pen's
# own pixels come from render_pen.sh; run fonts.sh once before this.
# A fourth argument draws another page of pen-unified/ instead of the home:
#   render_mac.sh 0 /tmp/library.png "" LibraryPage.qml   (the third argument is
#   the tile to light: empty for another page, and quoted, or the page name takes its place)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
BUILD="${BUILD:-/tmp/ui-preview-mac}"
PAGE="${1:?a page: 0 or 1}"
OUT="${2:?an output png}"
LIT="${3:-}"
WHICH="${4:-CastleHome.qml}"

python3 "$HERE/prepare.py" "$BUILD" --fonts mac --page "$WHICH" >/dev/null
uv run --offline --project "$ROOT" --with pyside6-essentials --with pillow python "$HERE/render.py" \
    "$BUILD" "$PAGE" "$OUT" "$LIT" "$WHICH"
uv run --offline --project "$ROOT" --with pillow python "$HERE/blowup.py" "$OUT" 4
