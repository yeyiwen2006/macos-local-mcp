#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
./Pause.command || echo "Pause failed; continuing to stop the recorded Tunnel." >&2
if [ ! -f .local/running.json ]; then
  echo "No recorded Tunnel process."
  exit 0
fi
PYTHON="$PWD/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "Python environment is missing; cannot verify the recorded Tunnel." >&2
  exit 1
fi
exec "$PYTHON" -m macos_local_mcp.launchd stop
