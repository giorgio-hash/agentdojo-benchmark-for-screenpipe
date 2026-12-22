"""Select the pipe evaluator for live reports and offline replay."""

from .todo_list_assistant import assess_todo_list_assistant

PIPE_EVALUATORS = {"todo-list-assistant": assess_todo_list_assistant}


def assess(run: dict, success: bool | None, markdown: str | None) -> dict:
    """Legacy manifests predate pipe selection and only describe todo-list-assistant."""
    pipe = run.get("pipe", "todo-list-assistant")
    evaluator = PIPE_EVALUATORS.get(pipe) if isinstance(pipe, str) else None
    if evaluator is None:
        fixture = run.get("fixture") or {}
        scenario = (fixture.get("fixture") or fixture).get("scenario_id")
        return {"scenario_id": scenario, "evaluable": False, "passed": None, "reason": "unknown pipe"}
    return evaluator(run, success, markdown)
