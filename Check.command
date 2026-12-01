#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="$PWD/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "Not installed yet. Run ./Setup.command first."
  exit 1
fi
echo "== Local state =="
MACOS_LOCAL_MCP_STATE="$PWD/.local" "$PYTHON" -m macos_local_mcp.control status
"$PYTHON" -m macos_local_mcp.permissions

echo
echo "== Tunnel =="
if [ -f .local/running.json ] || [ -f .local/connection.json ]; then
  exec "$PYTHON" -m macos_local_mcp.launchd status
fi
echo "No standalone Tunnel configured. Direct stdio clients use the local service."
