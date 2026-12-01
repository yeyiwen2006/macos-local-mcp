#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "Run ./Setup.command first." >&2
  exit 1
fi
mkdir -p .local
chmod 700 .local

read -r -p "Tunnel ID: " TUNNEL_ID
case "$TUNNEL_ID" in
  tunnel_*) ;;
  *) echo "Invalid Tunnel ID." >&2; exit 1 ;;
esac

read -r -s -p "Runtime API key (hidden): " RUNTIME_KEY
echo
if [ -z "$RUNTIME_KEY" ]; then
  echo "Empty runtime key is not allowed." >&2
  exit 1
fi

printf '%s' "$RUNTIME_KEY" | .venv/bin/python -m macos_local_mcp.connection "$TUNNEL_ID"
unset RUNTIME_KEY
echo "Saved Tunnel ID locally and runtime key in macOS Keychain."
