#!/bin/bash
# Fill pen-batches/wifi-icon-1/ from pen-unified/ and pen-scripts/: the home's
# Wi-Fi mark lit by our own minute probe (the owner found the mark empty on the
# pen on 2026-12-19: the factory fills connectSsid and netAvailable only inside
# its manual connect-Wi-Fi flow, so on the auto-joined pen both stay empty and
# the mark sat at its dim state for days).
#
# Both files of this batch are shared with other sessions, and volume-1 put its
# CastleHome.qml on the pen at 17:23 the same day: before staging, the pen's
# copy of each is compared with the trunk's (a4c57d5 here), and a pen copy that
# differs from the trunk aborts the fill — the batch must never replace another
# session's change that is not merged yet. The manifest is written here and not
# edited by hand.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
TRUNK=$(git -C "$ROOT" rev-parse --short=12 HEAD)

PEN_FILES="unified/CastleHome.qml housekeeping.sh"
adb_sha() {  # adb_sha <path on the pen>: the first 16 hex of its sha256
    "${ADB:-$HOME/android-sdk/platform-tools/adb}" -s "${SERIAL:-47834a6b4c257c36}" \
        shell "sha256sum $1" 2>/dev/null | cut -d' ' -f1 | cut -c1-16
}

# The pen must carry the tree this batch was cut FROM (8590ffd: the trunk with
# the homekeys id fix, before this feature's two files changed) — not the tree
# with the feature, which is what the batch itself is about to bring. A pen
# that differs from the base carries another session's unmerged change, and the
# batch must never replace it.
BASE=${BASE:-8590ffd}

for f in $PEN_FILES; do
    case "$f" in
        unified/CastleHome.qml) pen=/userdata/vibewand/unified/CastleHome.qml; git_path=pen-unified/CastleHome.qml ;;
        housekeeping.sh) pen=/userdata/vibewand/housekeeping.sh; git_path=pen-scripts/housekeeping.sh ;;
    esac
    base_sha=$(git -C "$ROOT" show "$BASE:$git_path" | sha256sum | cut -c1-16)
    pen_sha=$(adb_sha "$pen")
    [ -n "$pen_sha" ] || { echo "cannot read $pen on the pen (adb up?)" >&2; exit 1; }
    if [ "$pen_sha" != "$base_sha" ]; then
        echo "the pen's $pen differs from the batch's base $BASE ($pen_sha vs $base_sha):" >&2
        echo "another session's change is not merged yet — merge it first, never replace it" >&2
        exit 1
    fi
done

rm -f "$HERE/CastleHome.qml" "$HERE/housekeeping.sh" "$HERE/manifest"
cp "$ROOT/pen-unified/CastleHome.qml" "$HERE/CastleHome.qml"
cp "$ROOT/pen-scripts/housekeeping.sh" "$HERE/housekeeping.sh"
line() { echo "$1 | $2 | $3"; }
{
    echo "# The home's Wi-Fi mark lit by our own minute probe: housekeeping.sh writes"
    echo "# net.json (Wi-Fi holds an address, the hub answers healthz), CastleHome.qml"
    echo "# reads it through the hook at /state/net once a minute and keeps the factory"
    echo "# signals as the fallback. Both files are shared with other sessions."
    echo "# file in this directory | path on the pen | mode"
    echo "# Written by make.sh from pen-unified/ and pen-scripts/: do not edit by hand."
    line CastleHome.qml /userdata/vibewand/unified/CastleHome.qml 644
    line housekeeping.sh /userdata/vibewand/housekeeping.sh 755
} >"$HERE/manifest"
chmod 644 "$HERE/CastleHome.qml"
chmod 755 "$HERE/housekeeping.sh" "$HERE/make.sh"
echo "wifi-icon-1 filled from $TRUNK: $(grep -cvE '^(#|$)' "$HERE/manifest") files, CastleHome.qml $(sha256sum "$HERE/CastleHome.qml" | cut -c1-12), housekeeping.sh $(sha256sum "$HERE/housekeeping.sh" | cut -c1-12)"
