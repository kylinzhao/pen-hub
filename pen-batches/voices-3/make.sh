#!/bin/bash
# Fill pen-batches/voices-3/ from its source: a sample that has not sounded in
# six seconds is asked for once more on a new connection.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cp "$HERE/../../pen-unified/voices_once.sh" "$HERE/voices_once.sh" && chmod 755 "$HERE/voices_once.sh"
echo "voices-3 filled"
