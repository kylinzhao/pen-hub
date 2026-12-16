#!/bin/bash
# Fill pen-batches/voices-2/ from its sources: the voices in pages like the
# home's, four on a page, with the pager at the foot; and the voices named by
# what they are.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cp "$HERE/../../pen-unified/VoicesPage.qml" "$HERE/VoicesPage.qml" && chmod 644 "$HERE/VoicesPage.qml"
cp "$HERE/../../pen-unified/voices.json" "$HERE/voices.json" && chmod 644 "$HERE/voices.json"
echo "voices-2 filled"
