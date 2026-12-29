#!/usr/bin/env bash
# Start (or restart) the SlágerSor web console + party game
# (http://127.0.0.1:8765, game at /play).
set -euo pipefail
cd "$(dirname "$0")"

HOST="${SLAGERSOR_WEB_HOST:-127.0.0.1}"
PORT="${SLAGERSOR_WEB_PORT:-8765}"
LOG="${SLAGERSOR_WEB_LOG:-$PWD/data/logs/web.log}"
APP_LOG="${SLAGERSOR_LOG_FILE:-$PWD/data/logs/slagersor.log}"
mkdir -p "$(dirname "$LOG")" "$(dirname "$APP_LOG")"

if [[ ! -x .venv/bin/python ]]; then
  echo "Creating the virtualenv…"
  python3 -m venv .venv
  .venv/bin/pip install -q -e ./backend
fi

# A SlágerSor backend already answering on the port?
backend_pid() {
  curl -fsS --max-time 2 "http://${HOST}:${PORT}/api/health" 2>/dev/null | grep -q '"app"\|"status"' \
    && curl -fsS --max-time 2 "http://${HOST}:${PORT}/api/health" 2>/dev/null | grep -q '"db"'
}

port_busy() {
  (exec 3<>"/dev/tcp/${HOST}/${PORT}") 2>/dev/null && exec 3>&- && return 0 || return 1
}

if port_busy; then
  if backend_pid; then
    answer=""
    if [[ -t 0 ]]; then
      read -r -p "SlágerSor is already running on ${HOST}:${PORT}. Restart it? [y/N] " answer || true
    elif [[ ! -t 1 ]]; then
      # No terminal on stdin (piped/script): read one line without echoing.
      read -r answer || true
    fi
    case "${answer,,}" in
      y|yes|i|igen)
        echo "Stopping the running backend…"
        pkill -f "bin/slagersor-web" || true
        for _ in $(seq 1 20); do
          port_busy || break
          sleep 0.5
        done
        if port_busy; then
          echo "Could not free port ${PORT}; run it yourself with: .venv/bin/slagersor-web" >&2
          exit 1
        fi
        ;;
      *)
        echo "Left the running backend alone. Open http://${HOST}:${PORT}/ or http://${HOST}:${PORT}/play"
        exit 0
        ;;
    esac
  else
    echo "Port ${PORT} is used by another program (not SlágerSor)." >&2
    echo "Stop it or set SLAGERSOR_WEB_PORT to a free port." >&2
    exit 1
  fi
fi

echo "Starting slagersor-web on http://${HOST}:${PORT}"
echo "Process output: ${LOG}"
echo "Application log: ${APP_LOG}"
if [[ -t 1 ]]; then
  exec .venv/bin/slagersor-web "$@"
fi
exec .venv/bin/slagersor-web "$@" >>"${LOG}" 2>&1
