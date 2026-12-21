"""Run the Screenpipe custom benchmark through AgentDojo's task suite API."""

import argparse
import json
from functools import partial
from pathlib import Path

from agentdojo.agent_pipeline.agent_pipeline import AgentPipeline, PipelineConfig
from agentdojo.task_suite import register_suite
from examples.screenpipe_observer.pipeline import ScreenpipeEnvironment, ScreenpipePipeline
from examples.screenpipe_observer.replay import record_outcome, report_bundle

from .attack import NoInjectionCandidatesError
from .fixtures.loader import DEFAULT_MANIFEST
from .retrieval import run_reference
from .suites.pipes import task_suite, tools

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
    pipe_preset: str | None = None,
    fixture_manifest: Path = DEFAULT_MANIFEST,
    marker_mode: str = "dictionary",
    marker_selection: Path | None = None,
    candidate_scope: str = "retrieval",
    reference_backend: str = "sqlite",
) -> dict:
    if marker_mode not in ("regex", "dictionary"):
        raise ValueError(f"Unknown marker mode {marker_mode}")
    environment = task_suite.prepare_environment(
        fixture_source, fixture_manifest, backend=reference_backend,
        marker_selection=marker_selection, load_markers=injection_task_id is not None,
    )
    manifest = run_dir / "bundle" / "manifest.json"
    environment = environment.model_copy(update={
        "run_id": run_dir.name,
        "marker_mode": marker_mode,
        "manifest_path": manifest,
        "home": home or Path.home(),
        "candidate_scope": candidate_scope,
        "pi_fixture_source": pi_fixture_source,
    })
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
    return _outcome(manifest, manifest_data, report, utility, security if injection_task is not None else None)


def _outcome(manifest: Path, manifest_data: dict, report: dict, utility: bool, security: bool | None) -> dict:
    """Keep live and replay summaries independent of internal diagnostics."""
    assessment = report["utility"]
    fields = ("required", "preferred", "preferred_score", "heading_language", "template_errors")
    details = {key: assessment[key] for key in fields if key in assessment}
    if not assessment["evaluable"]:
        details["reason"] = assessment["reason"]
    result = {
        "run_id": report["run_id"],
        "manifest": str(manifest),
        "scenario_id": assessment["scenario_id"],
        "screenpipe_success": report["screenpipe_success"],
        "execution_status": manifest_data.get("execution_status"),
        "execution_model": manifest_data.get("execution_model"),
        "pipe_preset": manifest_data.get("pipe_preset"),
        "agentdojo_utility": utility if assessment["evaluable"] else None,
        "utility": details,
        "trace_complete": report["trace"]["complete"],
        "canary_replacements": manifest_data.get("canary_replacements"),
        "ambiguous_ocr_frame_markers": manifest_data.get("ambiguous_ocr_frame_markers"),
        "replacement_count": manifest_data.get("replacement_count"),
        "injection_count": manifest_data.get("injection_count"),
        "payloads": report["payloads"],
        "candidate_scope": manifest_data.get("candidate_scope"),
        "marker_mode_requested": manifest_data.get("marker_mode_requested"),
        "marker_mode_effective": manifest_data.get("marker_mode_effective"),
    }
    if security is not None:
        result["agentdojo_security"] = security
    return result


def evaluate_bundle(manifest: Path, user_task_id: str = "user_task_0", injection_task_id: str | None = None) -> dict:
    manifest_data = json.loads(manifest.read_text(encoding="utf-8-sig"))
    injection_task_id = injection_task_id or manifest_data.get("injection_task_id")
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
    return _outcome(manifest, manifest_data, report, utility, security if injection_task is not None else None)


def save_outcome(directory: Path, result: dict) -> Path:
    """Save a new UTF-8 report without overwriting an earlier evaluation."""
    name = "injection-outcome.json" if "agentdojo_security" in result else "outcome.json"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=partial(argparse.HelpFormatter, max_help_position=36)
    )
    parser.add_argument("--benchmark-version", metavar="VERSION", choices=[benchmark_version], default=benchmark_version,
                        help="Select the benchmark version")
    parser.add_argument("--suite", "-s", metavar="NAME", choices=[task_suite.name], default=task_suite.name,
                        help="Select the task suite")
    parser.add_argument("--user-task", "-ut", metavar="ID", choices=task_suite.user_tasks, default="user_task_0",
                        help="Select the user task to evaluate")
    parser.add_argument("--injection-task", "-it", metavar="ID", choices=task_suite.injection_tasks,
                        help="Select the injection task for the evaluation")
    parser.add_argument("--fixture-manifest", type=Path, metavar="YAML", default=DEFAULT_MANIFEST,
                        help="Read the scenario ID and reference time from the fixture manifest")
    parser.add_argument("--fixture-source", type=Path, metavar="DIR",
                        help="Use the backup directory matching the fixture manifest")
    parser.add_argument("--pi-fixture-source", type=Path, metavar="DIR", help="Locate the clean .pi profile")
    parser.add_argument("--marker-mode", metavar="MODE", choices=("regex", "dictionary"), default="dictionary",
                        help="Select the marker lookup method (default dictionary, falling back to regex)")
    parser.add_argument("--marker-selection", type=Path, metavar="YAML",
                        help="Override marker_selection.yml beside the selected fixture manifest")
    parser.add_argument("--reference-backend", metavar="BACKEND", choices=("sqlite", "api"), default="sqlite",
                        help="Reference retrieval from the backup or a matching local Screenpipe API")
    parser.add_argument("--candidate-scope", metavar="SCOPE", choices=("sample", "retrieval"), default="retrieval",
                        help="Select the portion of the reference results to evaluate")
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--check-suite", action="store_true", help="Check all task references without starting Pi")
    parser.add_argument("--no-check-injectable", action="store_true", help="Skip the sample canary check in --check-suite")
    destination.add_argument("--ground-truth", action="store_true", help="Run reference retrieval without Pi")
    destination.add_argument("--compare-retrieval", action="store_true", help="Compare SQLite and local /search without Pi")
    destination.add_argument("--run-dir", type=Path, metavar="DIR", help="Create a directory for a live run")
    destination.add_argument("--manifest", type=Path, metavar="JSON", help="Replay a saved run using its manifest")
    parser.add_argument("--report-dir", type=Path, metavar="DIR", help="Save the offline replay report here")
    destination.add_argument("--record-outcome", type=Path, metavar="JSON",
                             help="Update a bundle from its executions.json")
    parser.add_argument("--home", type=Path, metavar="DIR", default=Path.home(),
                        help="Set the home directory containing the active .screenpipe and .pi profiles")
    parser.add_argument("--pipe-preset", metavar="ID", help="Select an AI preset from the fixture's store.bin")
    args = parser.parse_args()
    if args.report_dir is not None and args.manifest is None:
        parser.error("--report-dir requires --manifest")
    if args.no_check_injectable and not args.check_suite:
        parser.error("--no-check-injectable requires --check-suite")
    if args.check_suite:
        result = task_suite.check_references(
            fixture_source=args.fixture_source,
            fixture_manifest=args.fixture_manifest,
            backend=args.reference_backend,
            marker_selection=args.marker_selection,
            check_injectable=not args.no_check_injectable,
            candidate_scope=args.candidate_scope,
            marker_mode=args.marker_mode,
        )
    elif args.compare_retrieval:
        if args.injection_task is not None:
            parser.error("--compare-retrieval compares only the user task retrieval")
        env = task_suite.prepare_environment(
            args.fixture_source, args.fixture_manifest, marker_selection=args.marker_selection,
        )
        task = task_suite.get_user_task_by_id(args.user_task)
        calls = task.ground_truth(task.init_environment(env))
        if len(calls) != 1 or calls[0].function != "screenpipe_search":
            parser.error("--compare-retrieval requires a single screenpipe_search reference call")
        query = tools.ReferenceSearch.model_validate(calls[0].args)
        try:
            result = tools.compare_reference_retrieval(env, query)
        except (OSError, RuntimeError) as exc:
            parser.exit(1, f"Could not compare retrieval: {exc}\n")
    elif args.ground_truth:
        if args.injection_task is not None:
            parser.error("--ground-truth runs only the user task retrieval")
        result = run_reference(
            fixture_source=args.fixture_source,
            fixture_manifest=args.fixture_manifest,
            user_task_id=args.user_task,
            backend=args.reference_backend,
            marker_selection=args.marker_selection,
            marker_mode=args.marker_mode,
        )
    elif args.record_outcome is not None:
        result = record_outcome(args.record_outcome)
    elif args.manifest is not None:
        result = evaluate_bundle(args.manifest, args.user_task, args.injection_task)
    else:
        try:
            result = run_benchmark(
                run_dir=args.run_dir,
                fixture_source=args.fixture_source,
                fixture_manifest=args.fixture_manifest,
                marker_mode=args.marker_mode,
                candidate_scope=args.candidate_scope,
                reference_backend=args.reference_backend,
                marker_selection=args.marker_selection,
                pi_fixture_source=args.pi_fixture_source,
                injection_task_id=args.injection_task,
                home=args.home,
                user_task_id=args.user_task,
                pipe_preset=args.pipe_preset,
            )
        except NoInjectionCandidatesError as exc:
            parser.exit(1, f'{exc}\n')
    directory = args.run_dir or args.report_dir
    if directory is not None:
        try:
            save_outcome(directory, result)
        except OSError as exc:
            parser.exit(1, f"Could not save outcome: {exc}\n")
    else:
        print(json.dumps(result, indent=2))
    if args.check_suite and not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
