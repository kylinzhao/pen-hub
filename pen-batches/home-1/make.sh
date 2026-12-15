#!/bin/bash
# Fill pen-batches/home-1/ from pen-unified/: the castle home alone.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cp "$HERE/../../pen-unified/CastleHome.qml" "$HERE/CastleHome.qml"
chmod 644 "$HERE/CastleHome.qml"
echo "home-1 filled: CastleHome.qml $(shasum -a 256 "$HERE/CastleHome.qml" | cut -c1-12)"
