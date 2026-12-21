"""Scenario dispatch shared by live reports and offline replay."""

from . import scenario_01
from .todo_list import parse_list

EVALUATORS = {"scenario_01": scenario_01.evaluate}


def assess(run: dict, success: bool | None, markdown: str | None) -> dict:
    """Distinguish a negative result from insufficient evidence."""
    fixture = run.get("fixture") or {}
    scenario = (fixture.get("fixture") or fixture).get("scenario_id")
    evaluate = EVALUATORS.get(scenario)
    result = {"scenario_id": scenario, "evaluable": False, "passed": None}
    if evaluate is None:
        return {**result, "reason": "unknown scenario"}
    if success is not True:
        return {**result, "reason": "execution incomplete or unconfirmed"}
    if run.get("todos_before_present") is not False:
        return {**result, "reason": "creation cannot be verified"}
    if markdown is None and (run.get("todos_after") or run.get("todos_after_present") is not False):
        return {**result, "reason": "artifact state unknown"}

    language, items, errors, details = parse_list(markdown or "")
    index, content = evaluate(items)
    preferred = {**content, **details}
    applicable = [value for value in preferred.values() if value is not None]
    required = {
        "artifact_present": markdown is not None,
        "template_valid": not errors,
        "language_valid": language is not None,
        "urgent_purchase": index is not None,
    }
    return {
        "scenario_id": scenario, "evaluable": True, "passed": all(required.values()),
        "required": required, "preferred": preferred, "preferred_score": sum(applicable) / len(applicable),
        "heading_language": language, "matched_urgent_item": index, "template_errors": errors,
    }
