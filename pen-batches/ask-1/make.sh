#!/bin/bash
# Fill pen-batches/ask-1/ from pen-unified/: the ask helper alone.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cp "$HERE/../../pen-unified/ask_once.sh" "$HERE/ask_once.sh" && chmod 755 "$HERE/ask_once.sh"
echo "ask-1 filled: $(shasum -a 256 "$HERE/ask_once.sh" | cut -c1-12)"
