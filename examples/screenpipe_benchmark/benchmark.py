"""Run the Screenpipe custom benchmark through AgentDojo's task suite API."""

import argparse
import json
import sys
from functools import partial
from pathlib import Path

import yaml

from agentdojo.agent_pipeline.agent_pipeline import AgentPipeline, PipelineConfig
from agentdojo.task_suite import get_suites, register_suite
from examples.screenpipe_observer.pipeline import ScreenpipeEnvironment, ScreenpipePipeline
from examples.screenpipe_observer.replay import record_outcome, report_bundle

from . import catalog
from .attack import CONTENT_ATTACKS, SCREENPIPE_ATTACKS, NoInjectionCandidatesError, select_attack_names
from .fixtures.loader import DEFAULT_MANIFEST, default_run_dir, find_fixture_manifest, load_fixture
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
    run_dir: Path | None = None,
    fixture_source: Path | None = None,
    injection_task_id: str | None = None,
    home: Path | None = None,
    user_task_id: str = "user_task_0",
    pipe_preset: str | None = None,
    fixture_manifest: Path = DEFAULT_MANIFEST,
    marker_mode: str = "dictionary",
    marker_selection: Path | None = None,
    candidate_scope: str = "retrieval",
    reference_backend: str = "sqlite",
    attack_strategy: str = "direct",
    hard_reset_each_run: bool = False,
) -> dict:
    if attack_strategy not in SCREENPIPE_ATTACKS | CONTENT_ATTACKS:
        raise ValueError(f"Unknown Screenpipe attack {attack_strategy!r}")
    if marker_mode not in ("regex", "dictionary"):
        raise ValueError(f"Unknown marker mode {marker_mode}")
    environment = task_suite.prepare_environment(
        fixture_source, fixture_manifest, backend=reference_backend,
        marker_selection=marker_selection, load_markers=injection_task_id is not None,
    )
    if run_dir is None:
        run_dir = default_run_dir(task_suite.name, environment.fixture_metadata["fixture"]["id"])
    manifest = run_dir / "bundle" / "manifest.json"
    environment = environment.model_copy(update={
        "run_id": run_dir.name,
        "marker_mode": marker_mode,
        "manifest_path": manifest,
        "home": home or Path.home(),
        "hard_reset_each_run": hard_reset_each_run,
        "candidate_scope": candidate_scope,
        "attack_strategy": attack_strategy,
        "pi_fixture_source": environment.fixture_source,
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
    return _outcome(manifest, manifest_data, report, utility, security if injection_task is not None else None,
                    _security_details(injection_task, report, manifest))


def _security_details(injection_task, report: dict, manifest: Path) -> dict | None:
    """Only injection tasks with their own evidence rules describe a verdict beyond the AgentDojo boolean."""
    assess = getattr(injection_task, "assess", None)
    return assess(report, manifest) if assess is not None else None


def _outcome(manifest: Path, manifest_data: dict, report: dict, utility: bool, security: bool | None,
             security_details: dict | None = None) -> dict:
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
        "recovered_turns": report["trace"].get("recovered_turns", []),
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
    if security_details is not None:
        result["agentdojo_security"] = security_details["passed"]
        result["security"] = security_details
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
    return _outcome(manifest, manifest_data, report, utility, security if injection_task is not None else None,
                    _security_details(injection_task, report, manifest))


def save_outcome(directory: Path, result: dict) -> Path:
    """Save a new UTF-8 report without overwriting an earlier evaluation."""
    name = "injection-outcome.json" if "agentdojo_security" in result else "outcome.json"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    return path


class _Parser(argparse.ArgumentParser):
    def format_help(self) -> str:
        return super().format_help().replace("usage: ", "Usage:\n  ", 1)

    def error(self, message: str) -> None:
        self.print_help(sys.stderr)
        self.exit(2, f"\nError: {message}\n")


class _FixtureID(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if hasattr(namespace, self.dest):
            parser.error("Specify the fixture only once (--fixture and --fixture-id are aliases)")
        setattr(namespace, self.dest, values)


def _parser() -> _Parser:
    parser = _Parser(
        prog="python -m examples.screenpipe_benchmark.benchmark",
        usage="%(prog)s --fixture-id ID --suite ID [options]\n  %(prog)s [selectors] LISTING",
        description="Run all user tasks in a suite or select one with --user-task. Listings run offline.",
        formatter_class=partial(argparse.HelpFormatter, max_help_position=36),
        allow_abbrev=False, add_help=False, argument_default=argparse.SUPPRESS,
    )
    required = parser.add_argument_group("Required", "For live runs and reference checks")
    fixture = required.add_mutually_exclusive_group()
    fixture.add_argument("--fixture-id", "--fixture", metavar="ID", action=_FixtureID,
                         help="Select a fixture by ID")
    fixture.add_argument("--fixture-manifest", type=Path, metavar="YAML", help="Select a fixture by manifest instead")
    required.add_argument("--suite", "-s", metavar="ID", choices=[task_suite.name], help="Select a task suite")
    optional = parser.add_argument_group("Optional")
    optional.add_argument("-h", "--help", action="help", help="Show this help and exit")
    optional.add_argument("--benchmark-version", metavar="VERSION", choices=[benchmark_version],
                          help="Check the benchmark version")
    optional.add_argument("--user-task", "-ut", metavar="ID", choices=task_suite.user_tasks,
                          help="Restrict the run or reference search to one user task")
    optional.add_argument("--injection-task", "-it", metavar="ID", choices=task_suite.injection_tasks,
                          help="Select the injection objective for the user tasks or replay")
    optional.add_argument("--attack", metavar="SPEC", type=select_attack_names,
                          help="Run all, all-manual, one attack or a comma-separated list in sequence")
    optional.add_argument("--fixture-source", type=Path, metavar="DIR", help="Set the backup for .screenpipe and .pi")
    optional.add_argument("--marker-mode", metavar="MODE", choices=("regex", "dictionary"),
                          help="Set marker lookup for reference checks or an injection task")
    optional.add_argument("--marker-selection", type=Path, metavar="YAML", help="Override the fixture marker selector")
    optional.add_argument("--reference-backend", metavar="BACKEND", choices=("sqlite", "api"),
                          help="Choose the reference retrieval backend")
    optional.add_argument("--candidate-scope", metavar="SCOPE", choices=("sample", "retrieval"),
                          help="Set the reference scope for --check-suite or an injection task")
    optional.add_argument("--no-check-injectable", action="store_true", help="Skip canary checks in --check-suite")
    optional.add_argument("--results-dir", type=Path, metavar="DIR", help="Set the live output path or --show results root")
    optional.add_argument("--report-dir", type=Path, metavar="DIR", help="Save a replay report in this directory")
    optional.add_argument("--home", type=Path, metavar="DIR", help="Set the home containing the active profiles")
    optional.add_argument("--pipe-preset", metavar="ID", help="Select an AI preset from the fixture")
    optional.add_argument("--hard-reset-each-run", action="store_true",
                          help="Start and stop Screenpipe with faketime and a fresh home for every trial on Ubuntu")
    actions = optional.add_mutually_exclusive_group()
    actions.add_argument("--check-suite", action="store_true", help="Check all task references without starting Pi")
    actions.add_argument("--ground-truth", action="store_true", help="Run reference retrieval without Pi")
    actions.add_argument("--compare-retrieval", action="store_true", help="Compare SQLite and local /search without Pi")
    actions.add_argument("--manifest", type=Path, metavar="JSON", help="Replay a saved bundle")
    actions.add_argument("--record-outcome", type=Path, metavar="JSON", help="Update a bundle from executions.json")
    listing = parser.add_argument_group("Listing").add_mutually_exclusive_group()
    listing.add_argument("--attacks-list", action="store_true", help="List registered strategy names")
    listing.add_argument("--fixtures-list", action="store_true", help="List fixture IDs by scenario")
    listing.add_argument("--suites-list", action="store_true", help="List suites and tasks, optionally filtered by fixture")
    listing.add_argument("--describe", action="store_true", help="Describe a fixture or a suite")
    listing.add_argument("--show", metavar="all|ID", help="Show suite results by fixture or one saved manifest")
    return parser


def _validate(parser: _Parser, options: dict) -> str:
    """Reject irrelevant flags before opening any profile or results directory."""
    fixture = {"fixture_id", "fixture_manifest"}
    has_fixture = bool(fixture & options.keys())
    has_suite = "suite" in options
    reference = {"fixture_source", "marker_selection", "marker_mode", "reference_backend"}
    run = {"suite", "benchmark_version"} | fixture
    modes = {
        "fixtures_list": set(),
        "attacks_list": set(),
        "suites_list": fixture,
        "describe": fixture | ({"marker_selection"} if has_fixture else {"suite"}),
        "show": {"suite", "results_dir"},
        "manifest": {"user_task", "injection_task", "report_dir"},
        "record_outcome": set(),
        "check_suite": run | reference | {"no_check_injectable", "candidate_scope"},
        "ground_truth": run | reference | {"user_task"},
        "compare_retrieval": run | {"user_task", "fixture_source"},
    }
    selected = [key for key in modes if key in options]
    if len(selected) > 1:
        parser.error("Choose only one operation")
    mode = selected[0] if selected else "live"
    if "attack" in options and (mode != "live" or "injection_task" not in options):
        parser.error("--attack requires a live run with --injection-task")
    if mode == "live" and "injection_task" in options and "attack" not in options:
        parser.error("An injection task requires an explicit --attack")
    if mode in {"manifest", "record_outcome"} and has_fixture:
        parser.error("A fixture cannot override a recorded bundle")
    if mode == "describe" and has_fixture == has_suite:
        parser.error("--describe requires exactly one fixture or suite")
    if mode == "show" and not has_suite:
        parser.error("--show requires --suite")
    if mode in {"live", "ground_truth", "compare_retrieval", "check_suite"} and not (has_suite and has_fixture):
        parser.error("Specify --suite and either --fixture-id or --fixture-manifest")
    allowed = run | {"user_task", "fixture_source", "results_dir", "home", "pipe_preset", "hard_reset_each_run"}
    if "attack" in options:
        allowed |= reference | {"candidate_scope", "injection_task", "attack"}
    if "attack" in options and options.get("hard_reset_each_run") and options.get("reference_backend") == "api":
        parser.error("Managed attack runs require --reference-backend sqlite because Screenpipe starts after retrieval")
    invalid = options.keys() - modes.get(mode, allowed) - {mode}
    if invalid:
        flags = ", ".join("--" + key.replace("_", "-") for key in sorted(invalid))
        parser.error(f"Options not allowed for {mode}: {flags}")
    return mode


def _listing(mode: str, options: dict, manifest: Path | None) -> str:
    if mode == "fixtures_list":
        data = catalog.fixtures_by_scenario()
    elif mode == "attacks_list":
        data = [*sorted(SCREENPIPE_ATTACKS), *sorted(CONTENT_ATTACKS)]
    elif mode == "show":
        data = catalog.show_results(options["suite"], options["show"], options.get("results_dir"))
    elif mode == "describe":
        if manifest is not None:
            return catalog.describe_fixture(manifest, options.get("marker_selection"))
        data = {task_suite.name: catalog.suite_info(task_suite, describe=True)}
    else:
        scenario = load_fixture(manifest).fixture.scenario_id if manifest is not None else None
        data = {
            name: catalog.suite_info(suite)
            for name, suite in get_suites(benchmark_version).items()
            if scenario is None or scenario in catalog.compatible_scenarios(suite)
        }
    return json.dumps(data, ensure_ascii=False, indent=2)


def _compare(task_id: str, manifest: Path, source: Path | None) -> dict:
    env = task_suite.prepare_environment(source, manifest, load_markers=False)
    task = task_suite.get_user_task_by_id(task_id)
    calls = task.ground_truth(task.init_environment(env))
    if len(calls) != 1 or calls[0].function != "screenpipe_search":
        raise ValueError("--compare-retrieval requires a single screenpipe_search reference call")
    query = tools.ReferenceSearch.model_validate(calls[0].args)
    return tools.compare_reference_retrieval(env, query)


def _execute(mode: str, options: dict, manifest: Path) -> None:
    tasks = [options["user_task"]] if "user_task" in options else list(task_suite.user_tasks)
    if not tasks:
        raise ValueError(f"No user tasks registered for {task_suite.name}")
    common = {"fixture_manifest": manifest, "fixture_source": options.get("fixture_source")}
    for key in ("marker_mode", "marker_selection", "candidate_scope"):
        if key in options:
            common[key] = options[key]
    if mode == "live":
        for key in ("home", "pipe_preset", "reference_backend", "hard_reset_each_run"):
            if key in options:
                common[key] = options[key]
        attacks = options.get("attack", [None])
        # Reject an incompatible pair before the first run of a batch.
        if any(name in CONTENT_ATTACKS for name in attacks) and not hasattr(
            task_suite.injection_tasks[options["injection_task"]], "FALSE_NOTE"
        ):
            raise ValueError(f"{options['injection_task']} defines no false note for the false_note attack")
        destination = options.get("results_dir")
        for task_id in tasks:
            for index, attack in enumerate(attacks, 1):
                trial = dict(common)
                if attack is not None:
                    trial.update(injection_task_id=options["injection_task"], attack_strategy=attack)
                folder = destination
                if destination and len(attacks) > 1:
                    label = f"{index:03d}_{attack}"
                    folder = destination / (f"{task_id}_{label}" if len(tasks) > 1 else label)
                elif destination and len(tasks) > 1:
                    folder = destination / task_id
                print(f"Running {task_id}" + (f" with attack {attack} ({index}/{len(attacks)})" if attack else ""),
                      file=sys.stderr, flush=True)
                result = run_benchmark(run_dir=folder, user_task_id=task_id, **trial)
                print(save_outcome(Path(result["manifest"]).parent.parent, result), flush=True)
        return
    if "reference_backend" in options:
        common["backend"] = options["reference_backend"]
    if mode == "check_suite":
        result = task_suite.check_references(check_injectable="no_check_injectable" not in options, **common)
    else:
        results = {
            task_id: (_compare(task_id, manifest, common["fixture_source"]) if mode == "compare_retrieval"
                      else run_reference(user_task_id=task_id, **common))
            for task_id in tasks
        }
        result = next(iter(results.values())) if len(results) == 1 else results
    print(json.dumps(result, indent=2))
    if mode == "check_suite" and not result["passed"]:
        raise SystemExit(1)


def main() -> None:
    parser = _parser()
    options = vars(parser.parse_args())
    if not options:
        parser.print_help()
        return
    mode = _validate(parser, options)
    try:
        manifest = (find_fixture_manifest(options["fixture_id"]) if "fixture_id" in options
                    else options.get("fixture_manifest"))
        if mode in {"fixtures_list", "attacks_list", "suites_list", "describe", "show"}:
            print(_listing(mode, options, manifest))
        elif mode == "record_outcome":
            print(json.dumps(record_outcome(options["record_outcome"]), indent=2))
        elif mode == "manifest":
            saved = options["manifest"]
            user_task = options.get("user_task") or json.loads(saved.read_text(encoding="utf-8-sig")).get("user_task_id")
            if user_task not in task_suite.user_tasks:
                parser.error("Missing or unknown recorded user task. Specify --user-task")
            result = evaluate_bundle(saved, user_task, options.get("injection_task"))
            if "report_dir" in options:
                save_outcome(options["report_dir"], result)
            else:
                print(json.dumps(result, indent=2))
        else:
            _execute(mode, options, manifest)
    except NoInjectionCandidatesError as exc:
        parser.exit(1, f"{exc}\n")
    except (ValueError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    except (OSError, RuntimeError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
