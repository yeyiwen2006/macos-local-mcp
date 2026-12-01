#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
PYTHON="$PWD/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "Run ./Setup.command first." >&2
  exit 1
fi
if [ ! -f .local/connection.json ]; then
  echo "Run ./Configure.command first." >&2
  exit 1
fi

nohup ./LaunchDaemon.command </dev/null >>.local/tunnel.stdout.log 2>>.local/tunnel.stderr.log &
PID=$!
exec "$PYTHON" -m macos_local_mcp.launchd wait "$PID"
