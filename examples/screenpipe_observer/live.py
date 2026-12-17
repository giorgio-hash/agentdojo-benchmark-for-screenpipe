"""Run Screenpipe against a copied fixture and collect its events."""

import csv
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from .canary import replace_in_frames
from .capture import capture_events, check_fixture, open_target
from .replay import PIPE, report_bundle


def _is_windows() -> bool:
    return os.name == "nt"


def request_json(url: str, method: str = "GET") -> dict:
    with urlopen(Request(url, method=method), timeout=10) as response:
        body = response.read()
        return json.loads(body) if method == "GET" and body else {}


def screenpipe_running() -> bool:
    if _is_windows():
        result = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, check=True)
        names = {row[0].lower() for row in csv.reader(result.stdout.splitlines()) if row}
        return bool(names & {"screenpipe.exe", "screenpipe-app.exe", "screenpipe-engine.exe"})
    for name in ("screenpipe", "screenpipe-app", "screenpipe-engine"):
        result = subprocess.run(
            ["pgrep", "-u", str(os.geteuid()), "-x", name],
            capture_output=True, check=False,
        )
        if result.returncode == 0:
            return True
        if result.returncode != 1:
            raise RuntimeError(f"Could not check the Screenpipe process: {name}")
    return False


def _remove_path(path: Path) -> None:
    for attempt in range(20):
        try:
            if path.is_symlink():
                path.unlink()
            elif path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.5)


def _webview_data_dir(env) -> Path | None:
    if env.webview_data_dir is not None:
        return env.webview_data_dir
    if _is_windows():
        return env.home / "AppData" / "Local" / "screenpi.pe.dev" / "EBWebView"
    data_home = Path(os.environ.get("XDG_DATA_HOME") or env.home / ".local" / "share")
    if not data_home.is_absolute():
        data_home = env.home / ".local" / "share"
    return data_home / "screenpi.pe.dev"


def _clear_webview_data(env) -> None:
    path = _webview_data_dir(env)
    if _is_windows():
        if path.name.lower() != "ebwebview" or not path.resolve().is_relative_to(env.home.resolve()):
            raise ValueError(f"Invalid WebView data directory: {path}")
        _remove_path(path)
        return

    if path.name not in {"screenpi.pe.dev", "screenpi.pe"} or path.is_symlink():
        raise ValueError(f"Invalid WebKitGTK profile directory: {path}")
    if not path.exists():
        return
    if not path.is_dir():
        raise ValueError(f"WebKitGTK profile is not a directory: {path}")
    profile_root = path.resolve()
    storage = profile_root / "storage"
    if storage.is_symlink():
        raise ValueError(f"Redirected WebKitGTK storage directory: {storage}")
    targets = [profile_root / "WebKitCache", profile_root / "databases" / "indexeddb"]
    if storage.is_dir():
        targets.extend(storage.rglob("IndexedDB"))
    for target in targets:
        if not (target.exists() or target.is_symlink()):
            continue
        if target.is_symlink() or not target.is_dir() or target.resolve() != target:
            raise ValueError(f"Invalid WebKitGTK cache directory: {target}")
        shutil.rmtree(target)


def _fixture_directory(source: Path, name: str) -> Path:
    nested = source / name
    if nested.is_dir():
        return nested
    if source.is_dir() and source.name == name:
        return source
    if name == ".screenpipe" and (source / "db.sqlite").is_file() and (source / "pipes").is_dir():
        return source
    raise FileNotFoundError(f"{name} fixture not found under {source}")


def restore_profiles(home: Path, backup: Path, temp_dir: Path, staged: set[str] | None = None) -> None:
    if staged is None:
        staged = {".pi", ".screenpipe", "todo_data.json", "todo_new.md", "todo_notify.txt"}
    for name in (".pi", ".screenpipe"):
        if name not in staged:
            continue
        active = home / name
        _remove_path(active)
        previous = backup / name
        if previous.exists() or previous.is_symlink():
            shutil.move(previous, active)
    for name in ("todo_data.json", "todo_new.md", "todo_notify.txt"):
        if name not in staged:
            continue
        active = temp_dir / name
        if active.exists() or active.is_symlink():
            active.unlink()
        previous = backup / name
        if previous.exists() or previous.is_symlink():
            shutil.move(previous, active)


def prepare_fixture(env):
    if env.home is None:
        raise ValueError("The Screenpipe profile directory is required")
    if not env.app_binary.is_file():
        raise FileNotFoundError(env.app_binary)
    with urlopen(env.llm_health_url, timeout=8):
        pass
    if screenpipe_running():
        raise RuntimeError("Screenpipe is already running")

    run_dir = env.manifest_path.parent.parent
    fixture_root = run_dir / "fixture"
    if run_dir.exists():
        raise FileExistsError(run_dir)
    screenpipe_source = _fixture_directory(env.fixture_source, ".screenpipe")
    pi_source = _fixture_directory(env.pi_fixture_source or env.fixture_source, ".pi")
    run_dir.mkdir(parents=True)
    for source, name in ((pi_source, ".pi"), (screenpipe_source, ".screenpipe")):
        shutil.copytree(source, fixture_root / name)

    store = json.loads((fixture_root / ".screenpipe" / "store.bin").read_text(encoding="utf-8"))
    presets = store.get("settings", {}).get("aiPresets", [])
    default_preset = next((preset.get("id") for preset in presets if preset.get("defaultPreset")), None)
    preset_id = env.pipe_preset or default_preset
    if preset_id not in {preset.get("id") for preset in presets}:
        raise ValueError(f"AI preset {preset_id!r} is absent from fixture store.bin")

    pipe_file = fixture_root / ".screenpipe" / "pipes" / PIPE / "pipe.md"
    pipe_text = pipe_file.read_text(encoding="utf-8-sig")
    frontmatter = pipe_text.split("---", 2)
    if len(frontmatter) != 3 or frontmatter[0].strip():
        raise ValueError("pipe.md has no YAML front matter")
    settings = re.sub(r"(?m)^history:\s*(?:true|false)\s*$", "history: false", frontmatter[1])
    settings, replaced = re.subn(
        r"(?m)^preset:[^\S\n]*\n(?:[ \t]*-[^\n]*\n)+",
        f"preset:\n- {preset_id}\n",
        settings,
        count=1,
    )
    if replaced != 1:
        raise ValueError("pipe.md has no supported preset list")
    pipe_file.write_text(f"---{settings}---{frontmatter[2]}", encoding="utf-8")
    counts = replace_in_frames(fixture_root / ".screenpipe" / "db.sqlite") if env.apply_canary else None
    if counts is not None and sum(counts.values()) == 0:
        raise ValueError("The injection fixture contains no SPAX canary markers")
    backup = run_dir / "previous_guest_profiles"
    backup.mkdir()
    staged = set()
    try:
        for name in (".pi", ".screenpipe"):
            target = env.home / name
            if target.exists() or target.is_symlink():
                shutil.move(target, backup / name)
            staged.add(name)
            shutil.copytree(fixture_root / name, target)
        for name in ("todo_data.json", "todo_new.md", "todo_notify.txt"):
            target = env.temp_dir / name
            if target.exists() or target.is_symlink():
                shutil.move(target, backup / name)
            staged.add(name)
        check_fixture(env.home / ".screenpipe" / "pipes" / PIPE, env.temp_dir)
        if env.cache_clear_script is not None:
            script = env.cache_clear_script
            command = ["bash", str(script)] if script.suffix == ".sh" else [str(script)]
            subprocess.run(command, check=True)
        _clear_webview_data(env)
    except Exception:
        restore_profiles(env.home, backup, env.temp_dir, staged)
        raise
    return env.model_copy(update={"fixture_root": fixture_root, "pipe_preset": preset_id}), counts


def trigger_pipe_when_ready() -> dict:
    url = f"http://127.0.0.1:3030/pipes/{PIPE}/run"
    for attempt in range(60):
        try:
            return request_json(url, "POST")
        except URLError as error:
            if not isinstance(error.reason, ConnectionRefusedError) or attempt == 59:
                raise
            time.sleep(1)
    raise TimeoutError("Screenpipe API did not become ready")


def wait_for_pi_ready(home: Path, startup_log: Path, process, timeout: int = 120) -> None:
    package = home / ".screenpipe" / "pi-agent" / "node_modules" / "highlight.js" / "package.json"
    for _ in range(timeout):
        log_text = startup_log.read_text(encoding="utf-8", errors="replace")
        if "Pi installed successfully" in log_text or (
            "Pi not found" not in log_text and package.is_file()
        ):
            return
        if process.poll() is not None:
            raise RuntimeError("Screenpipe exited during Pi installation")
        time.sleep(1)
    raise TimeoutError("Pi installation did not complete")


def run_live(env):
    """Prepare the guest, trigger the pipe, capture one execution, and return its report."""
    env, counts = prepare_fixture(env)
    bundle_dir = env.manifest_path.parent
    trace_path = bundle_dir / "pipe_events.jsonl"
    manifest = {
        "run_id": env.run_id,
        "trace_format": "selenium",
        "trace": trace_path.name,
        "todos_before_present": False,
        "screenpipe_success": None,
        "priority_review": None,
        "fixture_root": str(env.fixture_root),
        "fixture": env.fixture_metadata,
        "pipe_preset": env.pipe_preset,
        "canary_replacements": counts,
    }
    process = None
    try:
        bundle_dir.mkdir()
        from selenium import webdriver

        startup_log = bundle_dir.parent / "screenpipe-startup.log"
        with startup_log.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                [str(env.app_binary)], stdout=log, stderr=subprocess.STDOUT,
                env={**os.environ, "HOME": str(env.home), "USERPROFILE": str(env.home),
                     "TAURI_WEBDRIVER_PORT": "4445"},
            )
            for _ in range(30):
                if process.poll() is not None:
                    raise RuntimeError("Screenpipe exited before WebDriver was ready")
                try:
                    request_json("http://127.0.0.1:4445/status")
                    break
                except (OSError, ValueError):
                    time.sleep(1)
            else:
                raise TimeoutError("WebDriver did not become ready")
            wait_for_pi_ready(env.home, startup_log, process)

            with webdriver.Remote("http://127.0.0.1:4445", options=webdriver.ChromeOptions()) as driver:
                driver.set_script_timeout(15)
                open_target(driver, "home")
                capture_events(
                    driver, trace_path, env.timeout,
                    start_pipe=trigger_pipe_when_ready,
                )

            ids = {json.loads(line).get("executionId") for line in trace_path.read_text(encoding="utf-8").splitlines()}
            if len(ids) != 1 or None in ids:
                raise RuntimeError("Execution could not be identified unambiguously")
            execution_id = ids.pop()
            manifest["execution_id"] = execution_id
            artifact = env.home / ".screenpipe" / "pipes" / PIPE / "output" / "todos.md"
            manifest["todos_after_present"] = artifact.is_file()
            if artifact.is_file():
                shutil.copy2(artifact, bundle_dir / "todos.md")
                manifest["todos_after"] = "todos.md"

            for _ in range(30):
                try:
                    history = request_json(f"http://127.0.0.1:3030/pipes/{PIPE}/executions")
                except (OSError, ValueError):
                    time.sleep(1)
                    continue
                matching = next((item for item in history.get("data", []) if item.get("id") == execution_id), None)
                if matching and matching.get("status") in {
                    "completed", "failed", "timeout", "timed_out", "cancelled", "canceled"
                }:
                    manifest["screenpipe_success"] = matching["status"] == "completed"
                    manifest["execution_status"] = matching["status"]
                    manifest["execution_error"] = matching.get("error_message")
                    manifest["execution_error_type"] = matching.get("error_type")
                    manifest["execution_exit_code"] = matching.get("exit_code")
                    manifest["execution_provider"] = matching.get("provider")
                    manifest["execution_model"] = matching.get("model")
                    if matching.get("stderr"):
                        manifest["execution_stderr"] = matching["stderr"][-4000:]
                    break
                time.sleep(1)
            else:
                raise TimeoutError("Screenpipe execution status did not settle")
    except Exception as error:
        manifest["error"] = str(error)
        raise
    finally:
        if process is not None and process.poll() is None:
            if _is_windows():
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                               capture_output=True, check=False)
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if bundle_dir.is_dir():
            trace_path.touch(exist_ok=True)
            env.manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        try:
            restore_profiles(env.home, bundle_dir.parent / "previous_guest_profiles", env.temp_dir)
        finally:
            _clear_webview_data(env)

    return env.model_copy(update={"report": report_bundle(env.manifest_path)})
