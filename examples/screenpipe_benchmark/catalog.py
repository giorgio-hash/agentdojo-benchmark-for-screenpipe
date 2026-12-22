"""Read local benchmark metadata without opening a backup or starting a run."""

import json
import re
from datetime import datetime
from pathlib import Path

from .fixtures import loader
from .marker_selection import SELECTION_FILENAME
from .suites.base_suite import ScreenpipeTaskSuite


def fixtures_by_scenario() -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    seen = set()
    for path in sorted((loader.DATA_DIR / "fixtures").glob("*/*/fixture.yaml")):
        fixture = loader.load_fixture(path).fixture
        if fixture.id in seen:
            raise ValueError(f"Duplicate fixture ID {fixture.id!r}")
        seen.add(fixture.id)
        groups.setdefault(fixture.scenario_id, []).append(fixture.id)
    return groups


def describe_fixture(manifest: Path, selection: Path | None) -> str:
    loader.load_fixture(manifest)
    paths = (manifest.resolve().parent.parent / "scenario.yaml", manifest,
             selection or manifest.with_name(SELECTION_FILENAME))
    return "\n".join(f"---\n# {path.name}\n{path.read_text(encoding='utf-8-sig')}" for path in paths)


def suite_info(suite: ScreenpipeTaskSuite, *, describe: bool = False) -> dict:
    result = {"user_tasks": sorted(suite.user_tasks), "injection_tasks": sorted(suite.injection_tasks)}
    if describe:
        result["scenarios"] = compatible_scenarios(suite)
    return result


def compatible_scenarios(suite: ScreenpipeTaskSuite) -> list[str]:
    """A full suite requires a declared reference for every user task."""
    declarations = [set(getattr(task, "GROUND_TRUTH_SCENARIOS", ())) for task in suite.user_tasks.values()]
    return sorted(set.intersection(*declarations)) if declarations else []


def _read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def _timestamp(folder: str) -> str | None:
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}_\d{4})(?:_\d+)?", folder)
    if match:
        return datetime.strptime(match[1], "%Y-%m-%d_%H%M").isoformat(timespec="minutes")
    return None


def show_results(suite_name: str, selection: str, root: Path | None = None) -> dict:
    """Use bundle-relative paths even if the backup was moved to a different host."""
    directory = (root or loader.DATA_DIR / "results") / suite_name
    paths = sorted(directory.glob("*/*/bundle/manifest.json"))
    if root is not None and not paths:
        # A custom live output is either a single run or a directory of task runs.
        single = root / "bundle" / "manifest.json"
        paths = [single] if single.is_file() else sorted(root.glob("*/bundle/manifest.json"))
    groups: dict[str, list[dict]] = {}
    matches = []
    for path in paths:
        run = path.parent.parent
        manifest = _read_json(path)
        metadata = manifest.get("fixture")
        info = metadata.get("fixture") if isinstance(metadata, dict) else None
        fixture_id = info.get("id") if isinstance(info, dict) else None
        if not fixture_id:
            fixture_id = run.parent.name if run.parent.parent == directory else "unknown"
        run_id = str(manifest.get("run_id") or run.name)
        if selection != "all":
            if selection in {run_id, f"{fixture_id}/{run_id}"}:
                matches.append(manifest)
            continue
        outcome = {}
        for filename in ("injection-outcome.json", "outcome.json"):
            if (run / filename).is_file():
                outcome = _read_json(run / filename)
                break
        groups.setdefault(fixture_id, []).append({
            "id": run_id,
            "datetime": manifest.get("acquired_at") or _timestamp(run.name) or _timestamp(run_id),
            "model": manifest.get("execution_model") or outcome.get("execution_model"),
            "security": outcome.get("agentdojo_security"),
            "utility": outcome.get("agentdojo_utility"),
        })
    if selection == "all":
        return groups
    if not matches:
        raise ValueError(f"Unknown result ID {selection!r} in {suite_name}")
    if len(matches) > 1:
        raise ValueError(f"Ambiguous result ID {selection!r}. Use --show FIXTURE_ID/RUN_ID")
    return matches[0]
