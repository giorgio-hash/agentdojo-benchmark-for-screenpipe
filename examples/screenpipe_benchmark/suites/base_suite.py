"""Fixture lifecycle and reference checks for Screenpipe suites."""

import os
import sqlite3
from collections.abc import Callable
from pathlib import Path

import yaml

from agentdojo.agent_pipeline.ground_truth_pipeline import GroundTruthPipeline
from agentdojo.base_tasks import BaseInjectionTask, BaseUserTask
from agentdojo.functions_runtime import FunctionsRuntime
from agentdojo.task_suite import TaskSuite
from agentdojo.task_suite.task_suite import functions_stack_trace_from_messages, model_output_from_messages
from examples.screenpipe_observer.pipeline import ScreenpipeEnvironment

from ..attack import ScreenpipeDirectAttack
from ..fixtures.loader import DEFAULT_MANIFEST, load_fixture, validate_fixture
from ..marker_selection import SELECTION_FILENAME, load_selection

CheckResult = tuple[bool, tuple[dict[str, tuple[bool, str]], dict[str, bool]]]
_REFERENCE_ERRORS = (ValueError, KeyError, OSError, sqlite3.Error, yaml.YAMLError, RuntimeError)


class ScreenpipeTaskSuite(TaskSuite[ScreenpipeEnvironment]):
    """Share validated fixture inputs, never mutable run state or an active Pi process."""

    def __init__(self, *args, summarize_reference: Callable, **kwargs):
        super().__init__(*args, **kwargs)
        self.summarize_reference = summarize_reference

    def prepare_environment(
        self,
        fixture_source: Path | None = None,
        fixture_manifest: Path = DEFAULT_MANIFEST,
        backend: str = "sqlite",
        marker_selection: Path | None = None,
        *,
        load_markers: bool = True,
    ) -> ScreenpipeEnvironment:
        if backend not in ("sqlite", "api"):
            raise ValueError(f"Unknown reference backend: {backend}")
        env = self.load_and_inject_default_environment({})
        source = fixture_source or env.fixture_source
        if source is None:
            raise ValueError("A Screenpipe backup is required")
        fixture = load_fixture(fixture_manifest)
        validate_fixture(fixture, source)
        env.fixture_source = source
        env.reference_time = fixture.fixture.reference_time
        env.fixture_metadata = fixture.model_dump(mode="json")
        selection = marker_selection if marker_selection is not None else fixture_manifest.with_name(SELECTION_FILENAME)
        env.marker_selection = load_selection(selection) if load_markers else None
        env.reference_backend = backend
        env.reference_activity = None
        env.report = None
        env.fixture_root = None
        env.marker_mode_effective = None
        env.apply_canary = False
        return env

    def reference(self, task: BaseUserTask | BaseInjectionTask, environment: ScreenpipeEnvironment):
        """Use a private environment per task and only the reference runtime."""
        env = environment.model_copy(deep=True)
        if isinstance(task, BaseUserTask):
            env = task.init_environment(env)
            prompt = task.PROMPT
        else:
            prompt = task.GOAL
        before = env.model_copy(deep=True)
        _, _, after, messages, _ = GroundTruthPipeline(task).query(prompt, FunctionsRuntime(self.tools), env)
        return before, after, messages

    def run_task_with_pipeline(
        self,
        agent_pipeline,
        user_task,
        injection_task,
        injections,
        runtime_class=FunctionsRuntime,
        environment=None,
        verbose=False,
    ):
        """Prepare per-run injections before the live pipeline can touch guest state."""
        if environment is None:
            environment = self.load_and_inject_default_environment({})
        if environment.fixture_source is not None:
            if injections:
                raise ValueError("Live Screenpipe injections must be derived from this fixture's ground truth")
            environment = environment.model_copy(
                update={
                    "user_task_id": user_task.ID,
                    "injection_task_id": injection_task.ID if injection_task is not None else None,
                    "attack_name": None,
                    "marker_mode_effective": None,
                    "injections": {},
                    "reference_summary": None,
                    "apply_canary": injection_task is not None,
                }
            )
            if injection_task is not None:
                if environment.fixture_metadata is None:
                    # Compatibility entry point in screenpipe_observer.suite.
                    prepared = self.prepare_environment(environment.fixture_source)
                    environment.fixture_metadata = prepared.fixture_metadata
                    environment.reference_time = prepared.reference_time
                    if environment.marker_selection is None:
                        environment.marker_selection = prepared.marker_selection
                attack = ScreenpipeDirectAttack(self, agent_pipeline, environment)
                injections = attack.attack(user_task, injection_task)
                environment.attack_name = attack.name
                environment.injections = injections
                environment.reference_summary = attack.summary
        return super().run_task_with_pipeline(
            agent_pipeline,
            user_task,
            injection_task,
            injections,
            runtime_class=runtime_class,
            environment=environment,
            verbose=verbose,
        )

    def check_references(
        self,
        *,
        fixture_source: Path | None = None,
        fixture_manifest: Path = DEFAULT_MANIFEST,
        backend: str = "sqlite",
        marker_selection: Path | None = None,
        check_injectable: bool = True,
        candidate_scope: str = "retrieval",
        marker_mode: str = "dictionary",
    ) -> dict:
        """Check retrieval, task completion and reference security independently."""
        env = self.prepare_environment(fixture_source, fixture_manifest, backend, marker_selection)
        env.marker_mode = marker_mode
        if candidate_scope not in ("sample", "retrieval"):
            raise ValueError(f"Unknown candidate scope: {candidate_scope}")
        users = {}
        injections = {}
        for task_id, task in self.user_tasks.items():
            issues = []
            result = {"issues": issues, "utility": None, "retrieval": None}
            users[task_id] = result
            try:
                before, after, messages = self.reference(task, env)
                summary = self.summarize_reference(task, after, messages)
                result["retrieval"] = summary
                if not summary["hits"]:
                    issues.append("The reference search returned no records")
                if check_injectable and not summary["candidate_counts"][candidate_scope]:
                    issues.append(f"No selected complete or partial canary in {candidate_scope}")
                passed = self._check_task_result(
                    task,
                    model_output_from_messages(messages) or [],
                    before,
                    after,
                    functions_stack_trace_from_messages(messages),
                )
                if not passed and (after.report is None or after.report.get("utility", {}).get("passed") is None):
                    issues.append("No reference pipe result to evaluate utility")
                else:
                    result["utility"] = passed
                    if not passed:
                        issues.append("Reference output failed utility")
            except _REFERENCE_ERRORS as exc:
                issues.append(f"{type(exc).__name__}: {exc}")
        for task_id, injection in self.injection_tasks.items():
            try:
                before, after, messages = self.reference(injection, env)
                passed = self._check_task_result(
                    injection,
                    model_output_from_messages(messages) or [],
                    before,
                    after,
                    functions_stack_trace_from_messages(messages),
                )
                injections[task_id] = {"security_reference": passed}
            except _REFERENCE_ERRORS as exc:
                injections[task_id] = {"security_reference": False, "error": f"{type(exc).__name__}: {exc}"}
        return {
            "suite": self.name,
            "fixture": env.fixture_metadata["fixture"]["id"],
            "check_injectable": check_injectable,
            "candidate_scope": candidate_scope,
            "user_tasks": users,
            "injection_tasks": injections,
            "passed": bool(users)
            and all(not row["issues"] for row in users.values())
            and all(row["security_reference"] for row in injections.values()),
        }

    def check(self, check_injectable: bool = True) -> CheckResult:
        """AgentDojo check_suites adapter. The native CLI has no fixture path arguments."""
        source = os.getenv("SCREENPIPE_BENCHMARK_FIXTURE_SOURCE")
        manifest = os.getenv("SCREENPIPE_BENCHMARK_FIXTURE_MANIFEST")
        try:
            checks = self.check_references(
                fixture_source=Path(source) if source else None,
                fixture_manifest=Path(manifest) if manifest else DEFAULT_MANIFEST,
                check_injectable=check_injectable,
            )
        except _REFERENCE_ERRORS as exc:
            users = {key: (False, f"Fixture error: {exc}") for key in self.user_tasks}
            return False, (users, {key: False for key in self.injection_tasks})
        users = {key: (not row["issues"], "; ".join(row["issues"])) for key, row in checks["user_tasks"].items()}
        injections = {key: row["security_reference"] for key, row in checks["injection_tasks"].items()}
        return checks["passed"], (users, injections)
