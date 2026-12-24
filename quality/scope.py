"""Screenpipe source roots relative to the repository."""

from pathlib import Path

PACKAGES = (Path("examples/screenpipe_benchmark"), Path("examples/screenpipe_observer"))


def included(path: Path, root: Path) -> bool:
    path = path.resolve()
    return any(
        path.is_relative_to(root / package)
        and not {"runs", "__pycache__"}.intersection(path.relative_to(root / package).parts)
        for package in PACKAGES
    )
