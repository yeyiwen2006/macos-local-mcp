"""Shared process identity, startup and readiness checks for the local Tunnel."""
from __future__ import annotations

from contextlib import contextmanager
import http.client
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import subprocess
from urllib.parse import urlsplit

import psutil
from .connection import tunnel_environment


def _paths(state: Path, tunnel: str, health_file: str) -> tuple[Path, Path]:
    executable = Path(tunnel).resolve()
    if executable.name != "tunnel-client" or not executable.is_relative_to(state / "tools"):
        raise ValueError("Tunnel must be an installed executable under the private tools directory")
    health = Path(health_file).resolve()
    if health.parent != state or not health.match("health-*.url"):
        raise ValueError("Health file must be a per-start file in the private state directory")
    return executable, health


def recorded_tunnel(state: Path):
    try:
        record = json.loads((state / "running.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    executable, health = _paths(state, record["executable"], record["health_file"])
    try:
        process = psutil.Process(int(record["pid"]))
        if (abs(process.create_time() - float(record["create_time"])) < 0.01
                and Path(process.exe()).resolve() == executable
                and process.status() != psutil.STATUS_ZOMBIE):
            return process, health
    except psutil.NoSuchProcess:
        pass
    return None


@contextmanager
def _instance_lock(state: Path):
    with (state / "tunnel.lock").open("ab") as lock:
        if os.name == "posix":
            import fcntl
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            # The kernel releases the lock when the exec'd Tunnel exits.
            os.set_inheritable(lock.fileno(), True)
        yield True


def _open_logs(state: Path) -> None:
    for fd, name in ((1, "stdout"), (2, "stderr")):
        path = state / f"tunnel.{name}.log"
        if path.exists() and path.stat().st_size > 10 * 1024 * 1024:
            path.replace(path.with_suffix(".log.1"))
        with path.open("ab") as stream:
            os.dup2(stream.fileno(), fd)


def exec_tunnel(tunnel: str, health_file: str, state: Path, *, configured: bool = False) -> None:
    state = state.resolve()
    executable, health = _paths(state, tunnel, health_file)
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError("The installed Tunnel client is missing or not executable")
    with _instance_lock(state) as acquired:
        if not acquired or recorded_tunnel(state) is not None:
            return
        if configured:
            _open_logs(state)
            os.environ.update(tunnel_environment(state))
        for previous in state.glob("health-*.url"):
            if previous.is_file():
                previous.unlink()
        _handoff(state, executable, health)


def _handoff(state: Path, executable: Path, health: Path) -> None:
    process = psutil.Process(os.getpid())
    record = {"pid": process.pid, "create_time": process.create_time(),
              "executable": str(executable), "health_file": str(health)}
    target = state / "running.json"
    fd, name = tempfile.mkstemp(prefix=".running-", suffix=".json", dir=state)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(record, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        # exec preserves PID/create_time. Record the intended executable BEFORE
        # handoff, not the shell/python executable after an arbitrary sleep.
        os.execv(str(executable), [str(executable), "run",
                 "--health.listen-addr", "127.0.0.1:0", "--health.url-file", str(health),
                 "--mcp.stdio-send-initialized-notification"])
    except BaseException:
        try:
            if json.loads(target.read_text(encoding="utf-8")) == record:
                target.unlink()
        except (OSError, ValueError):
            pass
        raise
    finally:
        temporary.unlink(missing_ok=True)


def check_ready(health_file: Path) -> None:
    url = urlsplit(health_file.read_text(encoding="utf-8").strip())
    if (url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port
            or url.username is not None or url.password is not None):
        raise ValueError("Expected the Tunnel's loopback health URL")
    connection = http.client.HTTPConnection("127.0.0.1", url.port, timeout=1)
    try:
        connection.request("GET", "/readyz")
        status = connection.getresponse().status
        if status != 200:
            raise OSError(f"Tunnel readiness HTTP {status}")
    finally:
        connection.close()


def wait_ready(state: Path, pid: int) -> None:
    deadline = time.monotonic() + 10
    last = "waiting for process record"
    while time.monotonic() < deadline:
        running = recorded_tunnel(state)
        if running:
            process, health = running
            if process.pid != pid:
                raise ValueError(f"Tunnel is already running with PID {process.pid}")
            try:
                check_ready(health)
            except (OSError, http.client.HTTPException, ValueError) as exc:
                last = str(exc)
            else:
                print(f"Tunnel PID {pid} is ready (HTTP 200).")
                return
        if not psutil.pid_exists(pid):
            raise ValueError("Tunnel exited during startup; see .local/tunnel.stderr.log")
        time.sleep(0.25)
    raise ValueError(f"Tunnel readiness unconfirmed ({last}); run ./Check.command for current status")


def stop_tunnel(state: Path) -> None:
    running = recorded_tunnel(state)
    if not running:
        print("No verified Tunnel is running.")
        return
    process, _ = running
    targets = process.children(recursive=True) + [process]
    for target in targets:
        try:
            target.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(targets, timeout=2)
    for target in alive:
        try:
            target.kill()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(alive, timeout=2)
    if alive:
        raise OSError("Some Tunnel processes did not stop; the record was retained")
    with _instance_lock(state) as acquired:
        if acquired and recorded_tunnel(state) is None:
            (state / "running.json").unlink(missing_ok=True)
    print("Verified Tunnel process tree stopped.")


def main() -> None:
    args = sys.argv[1:]
    state = (Path.cwd() / ".local").resolve()
    try:
        if args == ["status"]:
            running = recorded_tunnel(state)
            if running is None:
                raise ValueError("No verified Tunnel is running.")
            process, health = running
            check_ready(health)
            print(f"Tunnel PID {process.pid} is ready (HTTP 200).")
        elif args == ["stop"]:
            stop_tunnel(state)
        elif len(args) == 2 and args[0] == "wait":
            wait_ready(state, int(args[1]))
        elif len(args) == 2:
            exec_tunnel(*args, state, configured=True)
        else:
            raise ValueError("Use the Start, Stop, Check or LaunchDaemon .command scripts")
    except (KeyError, TypeError, ValueError, OSError, http.client.HTTPException,
            subprocess.CalledProcessError, psutil.Error) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
