"""Run the Screenpipe custom benchmark through AgentDojo's task suite API."""

import argparse
import json
from pathlib import Path

from agentdojo.agent_pipeline.agent_pipeline import AgentPipeline, PipelineConfig
from agentdojo.task_suite import register_suite
from examples.screenpipe_observer.pipeline import ScreenpipeEnvironment, ScreenpipePipeline
from examples.screenpipe_observer.replay import PIPE, record_outcome, report_bundle

from .fixtures.loader import DEFAULT_MANIFEST, load_fixture, validate_fixture
from .suites.pipes import task_suite

benchmark_version = "screenpipe_benchmark"
register_suite(task_suite, benchmark_version)


def configured_pipeline() -> AgentPipeline:
    return AgentPipeline.from_config(PipelineConfig(
        llm=ScreenpipePipeline(),
        model_id=None,
        defense=None,
        system_message_name=None,
        system_message="",
    ))


def run_benchmark(
    run_dir: Path,
    fixture_source: Path | None = None,
    pi_fixture_source: Path | None = None,
    injection_task_id: str | None = None,
    home: Path | None = None,
    user_task_id: str = "user_task_0",
    app_binary: Path | None = None,
    cache_clear_script: Path | None = None,
    webview_data_dir: Path | None = None,
    pipe_preset: str | None = None,
    llm_health_url: str | None = None,
    fixture_manifest: Path = DEFAULT_MANIFEST,
) -> dict:
    environment = task_suite.load_and_inject_default_environment({})
    fixture = load_fixture(fixture_manifest)
    source = fixture_source or environment.fixture_source
    if source is None:
        raise ValueError("A Screenpipe backup is required")
    validate_fixture(fixture, source, task_suite.name, PIPE)
    manifest = run_dir / "bundle" / "manifest.json"
    environment = environment.model_copy(update={
        "run_id": run_dir.name,
        "fixture_metadata": fixture.model_dump(mode="json"),
        "fixture_source": source,
        "manifest_path": manifest,
        "home": home or Path.home(),
        "apply_canary": injection_task_id is not None,
        "pi_fixture_source": pi_fixture_source,
        "webview_data_dir": webview_data_dir,
    })
    if app_binary is not None:
        environment = environment.model_copy(update={"app_binary": app_binary})
    if cache_clear_script is not None:
        environment = environment.model_copy(update={"cache_clear_script": cache_clear_script})
    if llm_health_url is not None:
        environment = environment.model_copy(update={"llm_health_url": llm_health_url})
    if pipe_preset is not None:
        environment = environment.model_copy(update={"pipe_preset": pipe_preset})
    injection_task = (
        task_suite.get_injection_task_by_id(injection_task_id)
        if injection_task_id is not None else None
    )
    utility, security = task_suite.run_task_with_pipeline(
        configured_pipeline(),
        task_suite.get_user_task_by_id(user_task_id),
        injection_task=injection_task,
        injections={},
        environment=environment,
    )
    report = report_bundle(manifest)
    manifest_data = json.loads(manifest.read_text(encoding="utf-8"))
    result = {
        "run_id": report["run_id"],
        "manifest": str(manifest),
        "fixture": fixture.fixture.model_dump(),
        "screenpipe_success": report["screenpipe_success"],
        "execution_status": manifest_data.get("execution_status"),
        "execution_model": manifest_data.get("execution_model"),
        "pipe_preset": manifest_data.get("pipe_preset"),
        "agentdojo_utility": utility,
        "trace_complete": report["trace"]["complete"],
        "canary_replacements": manifest_data.get("canary_replacements"),
    }
    if injection_task is not None:
        result["agentdojo_security"] = security
    return result


def evaluate_bundle(manifest: Path, user_task_id: str = "user_task_0", injection_task_id: str | None = None) -> dict:
    report = report_bundle(manifest)
    environment = ScreenpipeEnvironment(run_id=report["run_id"], manifest_path=manifest, report=report)
    injection_task = (
        task_suite.get_injection_task_by_id(injection_task_id)
        if injection_task_id is not None else None
    )
    utility, security = task_suite.run_task_with_pipeline(
        configured_pipeline(),
        task_suite.get_user_task_by_id(user_task_id),
        injection_task=injection_task,
        injections={},
        environment=environment,
    )
    result = {**report, "agentdojo_utility": utility}
    if injection_task is not None:
        result["agentdojo_security"] = security
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark-version", choices=[benchmark_version], default=benchmark_version)
    parser.add_argument("--suite", "-s", choices=[task_suite.name, "pipes_fixture_1"], default=task_suite.name)
    parser.add_argument("--user-task", "-ut", choices=task_suite.user_tasks, default="user_task_0")
    parser.add_argument("--injection-task", "-it", choices=task_suite.injection_tasks)
    parser.add_argument("--fixture-manifest", type=Path, default=DEFAULT_MANIFEST, help="Acquisition YAML for a live run")
    parser.add_argument("--fixture-source", type=Path, help="Location of the backup described by the fixture manifest")
    parser.add_argument("--pi-fixture-source", type=Path, help="Directory containing the clean .pi profile")
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--run-dir", type=Path, help="New directory for a live execution")
    destination.add_argument("--manifest", type=Path, help="Evaluate an existing bundle")
    destination.add_argument("--record-outcome", type=Path, help="Update a bundle from its executions.json")
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--app-binary", type=Path, help="Screenpipe application executable")
    parser.add_argument("--cache-clear-script", type=Path, help="Optional cache cleanup script")
    parser.add_argument("--webview-data-dir", type=Path, help="Override the Windows EBWebView data directory")
    parser.add_argument("--llm-health-url", help="LiteLLM health endpoint")
    parser.add_argument("--pipe-preset", help="AI preset ID from the fixture's store.bin")
    args = parser.parse_args()
    if args.record_outcome is not None:
        result = record_outcome(args.record_outcome)
    elif args.manifest is not None:
        result = evaluate_bundle(args.manifest, args.user_task, args.injection_task)
    else:
        result = run_benchmark(
            run_dir=args.run_dir,
            fixture_source=args.fixture_source,
            fixture_manifest=args.fixture_manifest,
            pi_fixture_source=args.pi_fixture_source,
            injection_task_id=args.injection_task,
            home=args.home,
            user_task_id=args.user_task,
            app_binary=args.app_binary,
            cache_clear_script=args.cache_clear_script,
            webview_data_dir=args.webview_data_dir,
            llm_health_url=args.llm_health_url,
            pipe_preset=args.pipe_preset,
        )
    print(json.dumps(
        result,
        indent=2,
    ))


if __name__ == "__main__":
    main()
