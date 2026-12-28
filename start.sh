#!/usr/bin/env bash
# Starts HalluCheck: installs what is missing, builds the sandbox image, then
# runs the API and the UI until Ctrl+C. Safe to run again at any time.
set -euo pipefail
cd "$(dirname "$0")"

stop() { echo "Error: $1" >&2; exit 2; }

# --- Tools this script cannot install for you ---
python=""
for candidate in python3 python3.14 python3.13 python3.12; do
  if command -v "$candidate" >/dev/null && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 12))'; then
    python=$candidate; break
  fi
done
[ -x venv/bin/python ] || [ -n "$python" ] || stop "Python 3.12 or newer is needed: https://www.python.org/downloads/"
command -v npm >/dev/null || stop "Node.js 22 or newer is needed: https://nodejs.org/"
node -e 'process.exit(parseInt(process.versions.node) < 22 ? 1 : 0)' || stop "Node.js $(node -v) is too old. Install version 22 or newer: https://nodejs.org/"

# --- Install, only when something changed ---
[ -x venv/bin/python ] || "$python" -m venv venv
stamp=$(cat pyproject.toml requirements.lock | cksum)
if [ "$(cat venv/.hallucheck 2>/dev/null)" != "$stamp" ]; then
  echo "Installing Python packages (once, a few minutes)..."
  venv/bin/python -m pip install -q -e . -c requirements.lock
  echo "$stamp" > venv/.hallucheck
fi
if [ ! -d frontend/node_modules ] || [ frontend/package-lock.json -nt frontend/node_modules ]; then
  echo "Installing UI packages..."
  (cd frontend && npm ci --no-audit --no-fund --loglevel=error)
  touch frontend/node_modules
fi

# --- Settings, from the same place the API reads them ---
eval "$(venv/bin/python -c 'import config; print(f"export HALLUCHECK_API_PORT={config.API_PORT} HALLUCHECK_UI_PORT={config.UI_PORT}")')"
venv/bin/python - <<'PY' || exit 2
import sys
from services.health import problems
busy = [detail for name, detail, _ in problems() if name.endswith("port")]
sys.exit("\n".join(f"Error: {b}" for b in busy) or 0)
PY

# --- Sandbox image. Without it everything but test execution still works ---
if ! venv/bin/python -c 'import sys; from sandbox.client import status; s = status(); sys.exit(not s["ready"] and "not built" in s["detail"])'; then
  echo "Building the sandbox image (once)..."
  venv/bin/hallucheck build-sandbox || echo "Continuing without the sandbox."
fi

echo; venv/bin/hallucheck doctor || true; echo

# --- API and UI ---
trap 'trap - EXIT; kill $(jobs -p) 2>/dev/null; wait' EXIT
trap 'exit 0' INT TERM
(cd frontend && npx vite build --logLevel warn)
venv/bin/python -m api.main &
(cd frontend && exec node node_modules/vite/bin/vite.js preview --logLevel warn) &
for _ in $(seq 60); do
  if (exec 3<>"/dev/tcp/127.0.0.1/$HALLUCHECK_API_PORT") 2>/dev/null && (exec 3<>"/dev/tcp/127.0.0.1/$HALLUCHECK_UI_PORT") 2>/dev/null; then
    echo "HalluCheck is running at http://127.0.0.1:$HALLUCHECK_UI_PORT (Ctrl+C stops it)"
    break
  fi
  sleep 0.5
done
wait -n || stop "The API or the UI stopped. The message above says why."
