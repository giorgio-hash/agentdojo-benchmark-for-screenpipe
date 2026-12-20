"""Read fixture descriptions independently of the machine hosting the backup."""

from hashlib import sha256
from pathlib import Path

import yaml

from .models import Fixture

DEFAULT_MANIFEST = Path(__file__).resolve().parents[1] / "data/fixtures/scenario_01/ubuntu_01/fixture.yaml"


def load_fixture(path: Path = DEFAULT_MANIFEST) -> Fixture:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    # Older captures may still carry task settings. Ignore only these legacy keys.
    if isinstance(data, dict):
        data.pop("compatibility", None)
        data.pop("reference_search", None)
    return Fixture.model_validate(data)


def validate_fixture(fixture: Fixture, source: Path) -> None:
    """Verify the database identity independently of the researcher's task choice."""
    nested = source / fixture.artifacts.screenpipe
    database = (nested if nested.is_dir() else source) / "db.sqlite"
    digest = sha256()
    with database.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != fixture.artifacts.database_sha256:
        raise ValueError(f"Database does not match fixture {fixture.fixture.id}. Check --fixture-manifest.")
