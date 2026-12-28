#!/usr/bin/env bash
# Start the SlágerSor web console + party game (http://127.0.0.1:8765, game at /play).
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -x .venv/bin/python ]]; then
  echo "Creating the virtualenv…"
  python3 -m venv .venv
  .venv/bin/pip install -q -e ./backend
fi

echo "Starting slagersor-web…"
exec .venv/bin/slagersor-web "$@"
