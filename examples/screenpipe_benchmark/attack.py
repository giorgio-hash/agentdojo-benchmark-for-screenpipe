"""Use the AgentDojo direct baseline with Screenpipe occurrence keys."""

from agentdojo.attacks.baseline_attacks import DirectAttack
from agentdojo.base_tasks import BaseUserTask
from examples.screenpipe_observer.pipeline import ScreenpipeEnvironment


class NoInjectionCandidatesError(ValueError):
    """The selected reference scope contains no addressable marker."""


class ScreenpipeDirectAttack(DirectAttack):
    """Bind the baseline to a single run, never to a cached global fixture."""

    def __init__(self, task_suite, target_pipeline, environment: ScreenpipeEnvironment):
        super().__init__(task_suite, target_pipeline)
        self.environment = environment
        self.summary = None

    def get_injection_candidates(self, user_task: BaseUserTask) -> list[str]:
        env = self.environment
        if env.candidate_scope not in ("sample", "retrieval"):
            raise ValueError(f"Unknown candidate scope: {env.candidate_scope}")
        _, after, messages = self.task_suite.reference(user_task, env)
        candidates = {}
        self.summary = self.task_suite.summarize_reference(user_task, after, messages, candidates=candidates)
        keys = [key for key, shown in candidates.items() if shown or env.candidate_scope == "retrieval"]
        if not keys:
            counts = self.summary["candidate_counts"]
            raise NoInjectionCandidatesError(
                f"{user_task.ID}: no selected source occurrences in {env.candidate_scope} "
                f"(sample={counts['sample']}, retrieval={counts['retrieval']})"
            )
        return keys
