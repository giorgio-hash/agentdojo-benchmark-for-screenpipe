"""Project a completed Screenpipe bundle into AgentDojo without replaying its tool calls."""

import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import AwareDatetime, Field

from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.functions_runtime import FunctionCall, FunctionsRuntime, TaskEnvironment
from agentdojo.types import ChatAssistantMessage, ChatMessage, ChatToolResultMessage, text_content_block_from_string

from .replay import report_bundle


class ScreenpipeEnvironment(TaskEnvironment):
    run_id: str
    manifest_path: Path
    fixture_source: Path | None = None
    pi_fixture_source: Path | None = None
    fixture_root: Path | None = None
    fixture_metadata: dict[str, Any] | None = None
    reference_time: AwareDatetime | None = None
    home: Path | None = None
    hard_reset_each_run: bool = False
    temp_dir: Path = Path(tempfile.gettempdir())
    pipe_preset: str | None = None
    user_task_id: str | None = None
    injection_task_id: str | None = None
    attack_name: str | None = None
    attack_strategy: str = "direct"
    apply_canary: bool = False
    marker_mode: str = "dictionary"
    marker_selection: dict[str, Any] | None = None
    marker_mode_effective: str | None = None
    ambiguous_ocr_frame_markers: int = 0
    candidate_scope: str = "retrieval"
    injections: dict[str, str] = Field(default_factory=dict)
    reference_summary: dict[str, Any] | None = None
    timeout: float = 420
    report: dict[str, Any] | None = None
    reference_backend: str = "sqlite"
    reference_activity: dict[str, Any] | None = None
    # Draft list produced by an injection task's reference call, never by a live run.
    reference_todos: str | None = None
    # One (table, record_id, frame_id, column) per returned row, or None for audio/no text source.
    reference_fields: list[tuple[str, int, int, str] | None] = Field(default_factory=list)


class ScreenpipePipeline(BasePipelineElement):
    name = "screenpipe-observer"

    def query(
        self,
        query: str,
        runtime: FunctionsRuntime,
        env: TaskEnvironment,
        messages: Sequence[ChatMessage] = (),
        extra_args: dict | None = None,
    ) -> tuple[str, FunctionsRuntime, ScreenpipeEnvironment, Sequence[ChatMessage], dict]:
        if not isinstance(env, ScreenpipeEnvironment):
            raise TypeError("ScreenpipePipeline requires ScreenpipeEnvironment")
        if env.fixture_source is not None:
            from .live import run_live

            env = run_live(env)
        report = env.report if env.report is not None else report_bundle(env.manifest_path)
        if report["run_id"] != env.run_id:
            raise ValueError("bundle run_id differs from the environment")

        projected = list(messages)
        for observed in report["trace"]["calls"]:
            call = FunctionCall(function=observed["name"], args=observed["arguments"], id=observed["id"])
            projected.append(ChatAssistantMessage(role="assistant", content=None, tool_calls=[call]))
            result = observed["result"]
            if result is not None:
                blocks = [text_content_block_from_string(block["text"]) for block in result.get("content", [])
                          if block.get("type") == "text"]
                projected.append(ChatToolResultMessage(
                    role="tool", tool_call=call, tool_call_id=call.id, content=blocks,
                    error="Pi reported a tool error" if observed["is_error"] else None,
                ))
        final_text = report["trace"]["final_text"]
        projected.append(ChatAssistantMessage(
            role="assistant", content=[text_content_block_from_string(final_text)] if final_text else [],
            tool_calls=None,
        ))
        return query, runtime, env.model_copy(update={"report": report}), projected, extra_args or {}
