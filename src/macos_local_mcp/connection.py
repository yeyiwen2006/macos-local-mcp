"""Local Tunnel configuration and macOS Keychain access."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


SERVICE = "macos-local-mcp-runtime"


def configure(state: Path, tunnel_id: str, key: bytes) -> None:
    if not re.fullmatch(r"tunnel_[A-Za-z0-9_-]+", tunnel_id) or not key:
        raise ValueError("A Tunnel ID and a nonempty runtime key are required")
    fd, name = tempfile.mkstemp(dir=state, prefix=".connection-")
    candidate = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"tunnel_id": tunnel_id, "keychain_scope": "tunnel"}, stream)
        # security's command interpreter accepts hex password data on stdin.
        # The key stays out of argv and diagnostics, including on failure.
        command = f"add-generic-password -U -s {SERVICE} -a {tunnel_id} -X {key.hex()}\n"
        result = subprocess.run(["/usr/bin/security", "-i"], input=command.encode("ascii"),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode:
            raise ValueError("Keychain could not save the runtime key. Previous configuration retained.")
        candidate.replace(state / "connection.json")
    finally:
        candidate.unlink(missing_ok=True)


def tunnel_environment(state: Path) -> dict[str, str]:
    config = json.loads((state / "connection.json").read_text(encoding="utf-8"))
    tunnel_id = config["tunnel_id"]
    # Installations configured before 0.3.1 used their macOS username.
    account = tunnel_id if config.get("keychain_scope") == "tunnel" else os.environ["USER"]
    key = subprocess.check_output(["/usr/bin/security", "find-generic-password", "-s", SERVICE,
                                   "-a", account, "-w"], text=True).rstrip("\n")
    if not key:
        raise ValueError("No runtime key was returned by Keychain")
    return {"CONTROL_PLANE_TUNNEL_ID": tunnel_id, "CONTROL_PLANE_API_KEY": key}


if __name__ == "__main__":
    try:
        configure(Path.cwd() / ".local", sys.argv[1], sys.stdin.buffer.read())
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
