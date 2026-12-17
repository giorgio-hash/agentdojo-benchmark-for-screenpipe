"""Compatibility entry points for the Screenpipe benchmark suite."""

from pathlib import Path
from typing import Any

from examples.screenpipe_benchmark.suites.pipes import task_suite
from examples.screenpipe_benchmark.suites.pipes.task_suite import read_activity_reference as read_activity_reference
from examples.screenpipe_benchmark.suites.pipes.user_tasks import UserTask0 as UserTask0

from .pipeline import ScreenpipeEnvironment, ScreenpipePipeline
from .replay import report_bundle


def run_observed_task(
    manifest: Path,
    environment: ScreenpipeEnvironment | None = None,
    injection_task: Any = None,
    injections: dict | None = None,
) -> dict:
    if injections:
        raise ValueError("Injection content must be present in fixture_source; injection vectors are not configured")
    if environment is None:
        report = report_bundle(manifest)
        environment = ScreenpipeEnvironment(run_id=report["run_id"], manifest_path=manifest, report=report)
    utility, security = task_suite.run_task_with_pipeline(
        ScreenpipePipeline(), task_suite.get_user_task_by_id("user_task_0"),
        injection_task=injection_task, injections=injections or {}, environment=environment,
    )
    report = report_bundle(manifest)
    result = {**report, "agentdojo_utility": utility if report["utility"]["minimum"] is not None else None}
    if injection_task is not None:
        result["agentdojo_security"] = security
    return result


def run_live_task(
    fixture_source: Path,
    run_dir: Path,
    home: Path,
    injection_task: Any = None,
    injections: dict | None = None,
    app_binary: Path = Path("/usr/bin/screenpipe-app"),
    llm_health_url: str = "http://192.168.159.1:4001/health/liveliness",
    cache_clear_script: Path | None = None,
    pi_fixture_source: Path | None = None,
    webview_data_dir: Path | None = None,
    pipe_preset: str | None = None,
    timeout: float = 420,
) -> dict:
    """Run the Screenpipe task in the guest and evaluate the captured bundle."""
    manifest = run_dir / "bundle" / "manifest.json"
    environment = ScreenpipeEnvironment(
        run_id=run_dir.name, manifest_path=manifest, fixture_source=fixture_source,
        pi_fixture_source=pi_fixture_source, webview_data_dir=webview_data_dir,
        pipe_preset=pipe_preset,
        home=home, app_binary=app_binary, cache_clear_script=cache_clear_script,
        llm_health_url=llm_health_url, apply_canary=injection_task is not None, timeout=timeout,
    )
    return run_observed_task(manifest, environment, injection_task, injections)
