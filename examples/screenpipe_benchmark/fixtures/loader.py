"""Read fixture descriptions independently of the machine hosting the backup."""

from datetime import datetime
from hashlib import sha256
from pathlib import Path

import yaml

from .models import Fixture, ScenarioManifest

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DEFAULT_MANIFEST = DATA_DIR / "fixtures/scenario_01/ubuntu_01/fixture.yaml"


def _directory_name(value: str) -> str:
    if not value or value in {".", ".."} or any(char in value for char in "/\\:"):
        raise ValueError(f"Expected a single directory name, got {value!r}")
    return value


def find_fixture_manifest(fixture_id: str) -> Path:
    """Resolve the declared ID without inferring it from directory names."""
    root = DATA_DIR / "fixtures"
    matches = []
    for path in sorted(root.glob("*/*/fixture.yaml")):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
            declared_id = data["fixture"]["id"]
        except (OSError, ValueError, yaml.YAMLError, KeyError, TypeError) as exc:
            raise ValueError(f"Cannot read fixture.id from {path}: {exc}") from exc
        if declared_id == fixture_id:
            matches.append(path)
    if not matches:
        raise ValueError(f"Unknown fixture ID {fixture_id!r} under {root}")
    if len(matches) > 1:
        raise ValueError(f"Duplicate fixture ID {fixture_id!r}: {', '.join(map(str, matches))}")
    return matches[0]


def default_source(fixture_id: str) -> Path:
    return DATA_DIR / "resources" / _directory_name(fixture_id)


def default_run_dir(suite: str, fixture_id: str) -> Path:
    """Use the host clock, independent of the fixture's simulated time."""
    root = DATA_DIR / "results" / _directory_name(suite) / _directory_name(fixture_id)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    candidate = root / stamp
    number = 1
    while candidate.exists():
        number += 1
        candidate = root / f"{stamp}_{number:02d}"
    return candidate


def load_scenario(path: Path) -> ScenarioManifest:
    """Read the shared description independently of acquisition metadata."""
    return ScenarioManifest.model_validate(yaml.safe_load(path.read_text(encoding="utf-8-sig")))


def load_fixture(path: Path = DEFAULT_MANIFEST) -> Fixture:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    # Older captures may still carry task settings. Ignore only these legacy keys.
    if isinstance(data, dict):
        data.pop("compatibility", None)
        data.pop("reference_search", None)
    fixture = Fixture.model_validate(data)
    scenario_path = path.resolve().parent.parent / "scenario.yaml"
    scenario = load_scenario(scenario_path).scenario
    if fixture.fixture.scenario_id != scenario.id:
        raise ValueError(
            f"{path}: fixture.scenario_id={fixture.fixture.scenario_id!r} does not match "
            f"scenario.id={scenario.id!r} in {scenario_path}"
        )
    return fixture


def validate_fixture(fixture: Fixture, source: Path) -> None:
    """Verify the database identity independently of the researcher's task choice."""
    nested = source / ".screenpipe"
    database = (nested if nested.is_dir() else source) / "db.sqlite"
    digest = sha256()
    with database.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != fixture.artifacts.database_sha256:
        raise ValueError(f"Database does not match fixture {fixture.fixture.id}. Check --fixture-manifest.")
