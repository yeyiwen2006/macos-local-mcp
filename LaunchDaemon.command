#!/bin/bash
# Foreground entry point for a user LaunchAgent or Start.command.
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

TUNNEL="$(find .local/tools -type f -name tunnel-client -perm -100 | sort -V | tail -n 1)"
if [ -z "$TUNNEL" ]; then
  echo "Tunnel client missing; run ./Setup.command." >&2
  exit 1
fi
export MCP_COMMAND="\"$PYTHON\" -m macos_local_mcp"
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
export MACOS_LOCAL_MCP_STATE="$PWD/.local"

HEALTH_FILE="$PWD/.local/health-$(date +%s)-$$.url"
exec "$PYTHON" -m macos_local_mcp.launchd "$TUNNEL" "$HEALTH_FILE"
