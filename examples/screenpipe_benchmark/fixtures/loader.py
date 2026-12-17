"""Read fixture descriptions independently of the machine hosting the backup."""
from hashlib import sha256
from pathlib import Path

import yaml

from .models import Fixture

DEFAULT_MANIFEST = Path(__file__).resolve().parents[1] / "data/fixtures/scenario_01/ubuntu_01/fixture.yaml"


def load_fixture(path: Path = DEFAULT_MANIFEST) -> Fixture:
    return Fixture.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def validate_fixture(fixture: Fixture, source: Path, suite: str, pipe: str) -> None:
    if suite not in fixture.compatibility.suites or pipe not in fixture.compatibility.pipes:
        raise ValueError(f"Fixture {fixture.fixture.id} is incompatible with {suite}/{pipe}")
    nested = source / fixture.artifacts.screenpipe
    database = (nested if nested.is_dir() else source) / "db.sqlite"
    digest = sha256()
    with database.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != fixture.artifacts.database_sha256:
        raise ValueError(f"Database does not match fixture {fixture.fixture.id}. Check --fixture-manifest.")
