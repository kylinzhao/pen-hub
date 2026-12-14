#!/bin/sh
# Starts one service of pen-hub on the home server, under launchd.
#
#   run-service.sh hub        the hub: the pen's ports, the API and the owner's backend
#   run-service.sh gateway    the revival gateway: the four Sogou endpoints
#
# Secrets come from ~/pen-hub/shared/env (mode 600), never from the plist, so
# that one file is the only place on the server where the Hermes key lives
# outside Hermes itself. The release is whatever `current` points at.
set -u

ROOT="$HOME/pen-hub"
case "${1:-}" in
  hub) module=pen_hub ;;
  gateway) module=pen_hub.revival ;;
  *) echo "usage: run-service.sh hub|gateway" >&2; exit 64 ;;
esac
[ -r "$ROOT/shared/env" ] || { echo "no $ROOT/shared/env" >&2; exit 78; }
set -a
. "$ROOT/shared/env"
set +a
cd "$ROOT/shared" || exit 78
exec "$ROOT/current/.venv/bin/python" -m "$module"
