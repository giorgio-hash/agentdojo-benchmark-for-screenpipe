"""Own one Ubuntu Screenpipe process group and a disposable desktop profile."""

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

PORTS = (3030, 4445)


def _occupied() -> bool:
    for port in PORTS:
        with socket.socket() as sock:
            sock.settimeout(0.5)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return True
    return False


def _preload() -> dict[str, str]:
    try:
        import libfaketime
    except ImportError as exc:
        raise RuntimeError(
            "Install libfaketime with python -m pip install -r examples/screenpipe_observer/requirements-linux.txt"
        ) from exc
    _, additions = libfaketime.get_reload_information()
    return additions


def preflight() -> None:
    if sys.platform != "linux":
        raise RuntimeError("--hard-reset-each-run requires Ubuntu Linux")
    if not shutil.which("screenpipe-app"):
        raise RuntimeError("screenpipe-app must be available on PATH")
    _preload()
    if _occupied():
        raise RuntimeError("Port 3030 or 4445 is occupied. Stop the existing instance before a managed run.")


@contextmanager
def fresh_home(operator: Path, database: Path) -> Iterator[Path]:
    """Keep the original profiles and runtime outside the writable test home."""
    with TemporaryDirectory(prefix="screenpipe-run-") as directory:
        home = Path(directory).resolve()
        active = home / ".screenpipe"
        active.mkdir()
        shutil.copyfile(database, active / "db.sqlite")
        runtime = operator / ".screenpipe" / "pi-agent"
        if runtime.is_dir():
            shutil.copytree(runtime, active / "pi-agent", symlinks=True)
        yield home


def launch_settings(home: Path, reference_time: datetime) -> tuple[list[str], dict[str, str]]:
    if reference_time.utcoffset() is None:
        raise ValueError("A timezone-aware reference_time is required")
    settings = json.loads((home / ".screenpipe/store.bin").read_text(encoding="utf-8-sig")).get("settings", {})
    if any(settings.get(key) not in (None, "", "default") for key in ("dataDir", "data_dir")):
        raise ValueError("Managed runs require the fixture's default Screenpipe data directory")
    env = os.environ.copy()
    env.update(_preload())
    # X11 clients normally resolve this relative to the original HOME.
    authority = Path.home() / ".Xauthority"
    if authority.is_file():
        env.setdefault("XAUTHORITY", str(authority))
    env.update(HOME=str(home), SCREENPIPE_DATA_DIR=str(home / ".screenpipe"),
               XDG_CACHE_HOME=str(home / ".cache"), XDG_DATA_HOME=str(home / ".local/share"),
               XDG_CONFIG_HOME=str(home / ".config"), XDG_STATE_HOME=str(home / ".local/state"),
               TZ="Europe/Rome", FAKETIME_DONT_FAKE_MONOTONIC="1", DONT_FAKE_MONOTONIC="1",
               FAKETIME_DONT_RESET="1")
    env["PI_CODING_AGENT_DIR"] = str(home / ".pi/agent")
    env["FAKETIME"] = reference_time.astimezone(ZoneInfo(env["TZ"])).strftime("@%Y-%m-%d %H:%M:%S")
    return ["screenpipe-app"], env


def _check_clock(env: dict[str, str], reference_time: datetime) -> None:
    output = subprocess.check_output(["date", "-Iseconds"], env=env, text=True, timeout=5)
    observed = datetime.fromisoformat(output.strip())
    if abs((observed - reference_time).total_seconds()) > 2:
        raise RuntimeError(f"Unexpected simulated time {observed.isoformat()}, expected {reference_time.isoformat()}")


def _signal_group(pid: int, sig: int) -> bool:
    try:
        os.killpg(pid, sig)
        return True
    except ProcessLookupError:
        return False


def _stop(process: subprocess.Popen) -> None:
    for sig, timeout in ((signal.SIGTERM, 10), (signal.SIGKILL, 5)):
        _signal_group(process.pid, sig)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if process.poll() is not None and not _signal_group(process.pid, 0) and not _occupied():
                return
            time.sleep(0.1)
    raise RuntimeError("Screenpipe process group or service ports still active after shutdown")


@contextmanager
def running(home: Path, reference_time: datetime, ready: Callable[[], bool], timeout: float = 90) -> Iterator[None]:
    """Wait for both services without triggering a pipe. Always stop our own group."""
    command, env = launch_settings(home, reference_time)
    _check_clock(env, reference_time)
    if _occupied():
        raise RuntimeError("Screenpipe service ports became occupied before startup")
    process = subprocess.Popen(command, env=env, cwd=home, start_new_session=True)
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"Screenpipe exited during startup (status {process.returncode})")
            try:
                if ready():
                    break
            except (OSError, json.JSONDecodeError):
                pass
            time.sleep(0.5)
        else:
            raise TimeoutError("Screenpipe API and WebDriver did not become ready")
        yield
    finally:
        _stop(process)
