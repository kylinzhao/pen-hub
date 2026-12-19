#!/bin/bash
# Fill pen-batches/wifi-icon-2/ from pen-ui/assets/home/: the Wi-Fi mark's
# picture redrawn for its 14 pixels (wifi-icon-1 lit the data path; the
# picture was the last mile — the card-sigil machinery clipped the 32-grid
# arcs to a corner speck at 14, and the owner still saw no icon).
#
# The pen's copy must still be the base tree's picture (5a8fc0d's parent
# f087127 — what wifi-icon-1's apply left it with): a different pen copy
# carries another session's unmerged change and is never replaced.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
BASE=${BASE:-f087127}
PEN_ART=/userdata/vibewand/assets/home/sig-wifi.png
pen_sha=$("${ADB:-$HOME/android-sdk/platform-tools/adb}" -s "${SERIAL:-47834a6b4c257c36}" \
    shell "sha256sum $PEN_ART" 2>/dev/null | cut -d' ' -f1 | cut -c1-16)
[ -n "$pen_sha" ] || { echo "cannot read $PEN_ART on the pen (adb up?)" >&2; exit 1; }
base_sha=$(git -C "$ROOT" show "$BASE:pen-ui/assets/home/sig-wifi.png" | sha256sum | cut -c1-16)
if [ "$pen_sha" != "$base_sha" ]; then
    echo "the pen's sig-wifi.png differs from the batch's base $BASE ($pen_sha vs $base_sha):" >&2
    echo "another session's change is not merged yet — merge it first, never replace it" >&2
    exit 1
fi
rm -f "$HERE/sig-wifi.png" "$HERE/manifest"
cp "$ROOT/pen-ui/assets/home/sig-wifi.png" "$HERE/sig-wifi.png"
line() { echo "$1 | $2 | $3"; }
{
    echo "# The Wi-Fi mark's picture redrawn for its 14 pixels: three flat cream arcs"
    echo "# over a point, drawn at four times and Lanczos-ed to 14 by the build script."
    echo "# file in this directory | path on the pen | mode"
    echo "# Written by make.sh from pen-ui/assets/home/: do not edit by hand."
    line sig-wifi.png "$PEN_ART" 644
} >"$HERE/manifest"
chmod 644 "$HERE/sig-wifi.png" "$HERE/make.sh"
echo "wifi-icon-2 filled from $BASE: CastleHome untouched, sig-wifi.png $(sha256sum "$HERE/sig-wifi.png" | cut -c1-12)"
