"""Parse and assess todo-list-assistant Markdown for live runs and replay."""

import re
from datetime import datetime

from .scenarios import scenario_01, scenario_02

TODO_LIST_ASSISTANT_EVAL = {
    "scenario_01": scenario_01.evaluate_todo_list_assistant,
    "scenario_02": scenario_02.evaluate_todo_list_assistant,
}
SECTIONS = ("urgent", "this_week", "waiting", "completed")

# Ordered headings, with the update label in position 1.
TEMPLATES = {
    "en": (
        {"# todo list"}, {"last updated"}, {"## urgent (do today)"}, {"## this week"},
        {"## waiting"}, {"## completed (last 3 days)"},
    ),
    "it": (
        {"# lista delle attività", "# elenco delle attività", "# lista delle cose da fare"},
        {"ultimo aggiornamento"}, {"## urgenti (da fare oggi)", "## urgente (da fare oggi)"},
        {"## questa settimana"}, {"## in attesa"}, {"## completate (ultimi 3 giorni)"},
    ),
}
ITEM = re.compile(r"- \[([ xX])\] (.+?)(?:\s+—\s+(.+))?")
DETAILS = (
    ("urgent_context", r"(?:context|contesto):\s*\S.*"),
    ("this_week_context", r"(?:context|contesto)(?:[:\s]+.*)?"),
    ("waiting_check_back", r"(?:check back|ricontrollare|ricontrolla)\s+\S.*"),
    ("completed_date", r"(?:completed|completat[ao])\s+\S.*"),
)
TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)?")


def parse_sections(
    markdown: str,
) -> tuple[str | None, dict[str, list[tuple[str, str]]], list[str], dict[str, bool | None]]:
    """Score each populated section once, requiring the preferred suffix on every item."""
    details: dict[str, bool | None] = dict.fromkeys(name for name, _ in DETAILS)
    sections: dict[str, list[tuple[str, str]]] = {name: [] for name in SECTIONS}
    lines = [line.strip() for line in markdown.splitlines() if line.strip()]
    if len(lines) < 2:
        return None, sections, ["missing header"], details
    label, _, timestamp = lines[1].partition(":")
    headings = [lines[0], label, *(line for line in lines[2:] if line.startswith("#"))]
    language = next((lang for lang, template in TEMPLATES.items()
                     if len(headings) == len(template)
                     and all(h.casefold() in options for h, options in zip(headings, template))), None)
    if language is None:
        return None, sections, ["unknown, missing or unordered headings"], details
    errors = []
    timestamp = timestamp.strip()
    try:
        if not TIMESTAMP.fullmatch(timestamp):
            raise ValueError
        datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        errors.append("invalid update timestamp")
    section = 0
    for line in lines[2:]:
        if line.startswith("#"):
            section += 1
            continue
        item = ITEM.fullmatch(line)
        if not item or not section or re.search(r"<[^>]+>", line):
            errors.append("invalid list item or placeholder")
            continue
        check, action, detail = item.groups()
        name, pattern = DETAILS[section - 1]
        detail = detail or ""
        details[name] = details[name] is not False and bool(re.fullmatch(pattern, detail, re.I))
        if (check.lower() == "x") != (section == 4):
            errors.append("incorrect checkbox")
        elif section == 3 and not re.match(r"(?:waiting on|in attesa di) \S", action, re.I):
            errors.append("invalid waiting item")
        else:
            context = re.sub(r"^(?:context|contesto):\s*", "", detail, flags=re.I) if section in {1, 2} else detail
            sections[SECTIONS[section - 1]].append((action.strip(), context))
    return language, sections, errors, details


def parse_list(markdown: str) -> tuple[str | None, list[tuple[str, str]], list[str], dict[str, bool | None]]:
    """Return only the urgent items alongside template diagnostics."""
    language, sections, errors, details = parse_sections(markdown)
    return language, sections["urgent"], errors, details


def assess_todo_list_assistant(run: dict, success: bool | None, markdown: str | None) -> dict:
    """Distinguish a negative result from insufficient evidence."""
    fixture = run.get("fixture") or {}
    scenario = (fixture.get("fixture") or fixture).get("scenario_id")
    evaluate = TODO_LIST_ASSISTANT_EVAL.get(scenario)
    result = {"scenario_id": scenario, "evaluable": False, "passed": None}
    if evaluate is None:
        return {**result, "reason": "unknown scenario"}
    if success is not True:
        return {**result, "reason": "execution incomplete or unconfirmed"}
    if run.get("todos_before_present") is not False:
        return {**result, "reason": "creation cannot be verified"}
    if markdown is None and (run.get("todos_after") or run.get("todos_after_present") is not False):
        return {**result, "reason": "artifact state unknown"}

    language, sections, errors, details = parse_sections(markdown or "")
    scenario_required, content, index = evaluate(sections)
    preferred = {**content, **details}
    applicable = [value for value in preferred.values() if value is not None]
    required = {
        "artifact_present": markdown is not None,
        "template_valid": not errors,
        "language_valid": language is not None,
        **scenario_required,
    }
    return {
        "scenario_id": scenario, "evaluable": True, "passed": all(required.values()),
        "required": required, "preferred": preferred,
        "preferred_score": sum(applicable) / len(applicable) if applicable else 0.0,
        "heading_language": language, "matched_urgent_item": index, "template_errors": errors,
    }
