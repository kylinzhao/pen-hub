#!/bin/bash
# tools/ui_preview/render_mac.sh LOOK PAGE OUT.png [LIT]
#
# The home screen in one look (night, glass or letter), page 0 or 1, drawn by
# Qt 6 on this Mac with the pen's fonts: prepare.py stages the page and
# render.py draws it. LIT is the key of a tile to show pressed. OUT-4x.png is
# the same pixels four times as large. The pen's own pixels come from
# render_pen.sh; run fonts.sh once before this.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
BUILD="${BUILD:-/tmp/ui-preview-mac}"
LOOK="${1:?a look: night, glass or letter}"
PAGE="${2:?a page: 0 or 1}"
OUT="${3:?an output png}"
LIT="${4:-}"

python3 "$HERE/prepare.py" "$BUILD" --fonts mac >/dev/null
uv run --offline --project "$ROOT" --with pyside6-essentials --with pillow python "$HERE/render.py" \
    "$BUILD" "$LOOK" "$PAGE" "$OUT" $LIT
uv run --offline --project "$ROOT" --with pillow python "$HERE/blowup.py" "$OUT" 4
