"""Collect one task on an existing or automatically managed Screenpipe instance."""

import json
import shutil
import time
from collections import Counter
from contextlib import nullcontext
from datetime import datetime
from hashlib import sha256
from urllib.error import URLError
from urllib.request import Request, urlopen

from . import lifecycle
from .canary import FRAME_FIELDS, OCR_FIELDS
from .capture import capture_events, open_target
from .profiles import _fixture_directory, prepare_fixture
from .replay import PIPE, parse_trace, report_bundle
from .searches import payload_exposure


def request_json(url: str, method: str = "GET") -> dict:
    with urlopen(Request(url, method=method), timeout=10) as response:
        body = response.read()
        return json.loads(body) if method == "GET" and body else {}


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


def _payload_summary(injections: dict[str, str]) -> list[dict]:
    """Hash each distinct UTF-8 payload before any JSON escaping or tree mirroring."""
    counts = Counter(injections.values())
    return sorted(
        ({"sha256": sha256(text.encode("utf-8")).hexdigest(), "candidate_count": count}
         for text, count in counts.items()),
        key=lambda item: item["sha256"],
    )


def _manifest(env, counts):
    payloads = _payload_summary(env.injections) if env.apply_canary else []
    return {
        "run_id": env.run_id,
        "user_task_id": env.user_task_id,
        "injection_task_id": env.injection_task_id,
        "attack": env.attack_name,
        "payloads": payloads,
        "injection_count": len(env.injections) if env.apply_canary else 0,
        "replacement_count": sum(counts.values()) if counts else 0,
        "trace_format": "selenium",
        "trace": "pipe_events.jsonl",
        "todos_before_present": (env.home / ".screenpipe" / "pipes" / PIPE / "output" / "todos.md").is_file(),
        "screenpipe_success": None,
        "priority_review": None,
        "fixture_root": str(env.fixture_root),
        "fixture": env.fixture_metadata,
        "pipe": PIPE,
        "pipe_preset": env.pipe_preset,
        "canary_replacements": {
            **{f"frames.{field}": counts.get(field, 0) for field in FRAME_FIELDS},
            **{f"ocr_text.{field}": counts.get(field, 0) for field in OCR_FIELDS},
        } if counts is not None else None,
        "ambiguous_ocr_frame_markers": env.ambiguous_ocr_frame_markers if env.apply_canary else None,
        "marker_selection": env.marker_selection if env.apply_canary else None,
        "candidate_scope": env.candidate_scope if env.apply_canary else None,
        "reference_summary": env.reference_summary,
        "marker_mode_requested": env.marker_mode if env.apply_canary else None,
        "marker_mode_effective": env.marker_mode_effective,
    }


def _capture(env, manifest):
    from selenium import webdriver

    bundle_dir = env.manifest_path.parent
    trace_path = bundle_dir / manifest["trace"]
    payloads = manifest["payloads"]
    with webdriver.Remote("http://127.0.0.1:4445", options=webdriver.ChromeOptions()) as driver:
        driver.set_script_timeout(15)
        open_target(driver, "home")
        capture_events(
            driver, trace_path, env.timeout,
            start_pipe=trigger_pipe_when_ready,
            temp_dir=env.temp_dir,
        )

    lines = trace_path.read_text(encoding="utf-8").splitlines()
    ids = {json.loads(line).get("executionId") for line in lines}
    if len(ids) != 1 or None in ids:
        raise RuntimeError("Execution could not be identified unambiguously")
    execution_id = ids.pop()
    manifest["execution_id"] = execution_id
    if payloads:
        trace = parse_trace(lines, execution_id, streamed=True)
        observations = payload_exposure(trace, bundle_dir, env.injections)
        for payload in payloads:
            payload.update(observations.get(payload["sha256"], {}))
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


def _ready() -> bool:
    status = request_json("http://127.0.0.1:4445/status")
    if not status.get("value", {}).get("ready"):
        return False
    history = request_json(f"http://127.0.0.1:3030/pipes/{PIPE}/executions")
    if any(row.get("status") in {"running", "pending", "queued"} for row in history["data"]):
        raise RuntimeError(f"{PIPE} is already running")
    return True


def run_live(env):
    """Run one task on an existing instance or an isolated Ubuntu instance."""
    bundle_dir = env.manifest_path.parent
    run_dir = bundle_dir.parent
    if run_dir.exists():
        raise FileExistsError(run_dir)
    managed = env.hard_reset_each_run
    if managed:
        if env.home is None or env.fixture_source is None or env.reference_time is None:
            raise ValueError("Managed startup requires a home, fixture and reference_time")
        lifecycle.preflight()
        database = _fixture_directory(env.fixture_source, ".screenpipe") / "db.sqlite"
        profile = lifecycle.fresh_home(env.home, database)
    else:
        if not _ready():
            raise RuntimeError("Screenpipe WebDriver is not ready")
        profile = nullcontext(env.home)
    run_dir.mkdir(parents=True)
    acquired_at = datetime.now().astimezone().isoformat(timespec="seconds")
    bundle_dir.mkdir()
    manifest = {"run_id": env.run_id, "trace_format": "selenium", "trace": "pipe_events.jsonl"}
    try:
        with profile as home, prepare_fixture(env.model_copy(update={"home": home})) as (prepared, counts):
            manifest = _manifest(prepared, counts)
            instance = lifecycle.running(home, env.reference_time, _ready) if managed else nullcontext()
            with instance:
                _capture(prepared, manifest)
        manifest["restored"] = True
    except Exception as error:
        manifest["error"] = str(error)
        raise
    finally:
        if managed:
            manifest["hard_reset_each_run"] = True
            manifest["reference_time"] = env.reference_time.isoformat()
        manifest["acquired_at"] = acquired_at
        (bundle_dir / manifest["trace"]).touch(exist_ok=True)
        env.manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    return prepared.model_copy(update={"home": env.home, "report": report_bundle(env.manifest_path)})
