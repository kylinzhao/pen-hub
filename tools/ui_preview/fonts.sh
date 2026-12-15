#!/bin/bash
# tools/ui_preview/fonts.sh [DIR]
#
# Fetch the pen's two CJK families into FONT_DIR (default ~/.cache/pen-hub/fonts)
# so the Mac draws the pen's letters: Noto Serif SC (Source Han Serif; Heavy is
# the pen's 思源宋体, SemiBold bakes the home's names), and Noto Sans SC. They are
# the same designs as Adobe's and Google's open fonts (SIL OFL 1.1), under
# other names there; prepare.py renames them for the Mac. A download over
# about 10 MB is cut by the system proxy, so this resumes until it is whole.
set -euo pipefail

DIR="${1:-${HOME}/.cache/pen-hub/fonts}"
BASE_SANS=https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/SubsetOTF/SC
BASE_SERIF=https://raw.githubusercontent.com/notofonts/noto-cjk/main/Serif/SubsetOTF/SC
PROXY=()
if [ -n "${PEN_HUB_PROXY:-}" ]; then PROXY=(-x "$PEN_HUB_PROXY"); fi
mkdir -p "$DIR"
for url in "$BASE_SERIF/NotoSerifSC-Black.otf" "$BASE_SERIF/NotoSerifSC-SemiBold.otf" "$BASE_SANS/NotoSansSC-Regular.otf" "$BASE_SANS/NotoSansSC-Bold.otf"; do
    curl -sS -L "${PROXY[@]}" -C - --retry 10 --retry-delay 2 --retry-all-errors -o "$DIR/$(basename "$url")" "$url"
done
ls -la "$DIR"
