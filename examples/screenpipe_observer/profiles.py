"""Prepare fixture files in an operator profile or in an isolated test home."""

import filecmp
import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from .canary import materialize
from .capture import check_fixture
from .replay import PIPE

_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")
PIPE_TEMP_FILES = ("todo_data.json", "todo_new.md", "todo_notify.txt")


def _fixture_directory(source: Path, name: str) -> Path:
    nested = source / name
    if nested.is_dir():
        return nested
    if source.is_dir() and source.name == name:
        return source
    if name == ".screenpipe" and (source / "db.sqlite").is_file() and (source / "pipes").is_dir():
        return source
    raise FileNotFoundError(f"{name} fixture not found under {source}")


def _check_path(path: Path):
    if path.is_symlink() or getattr(path, "is_junction", lambda: False)() or path.resolve() != path.absolute():
        raise ValueError(f"Refusing redirected profile path: {path}")


def _sync(source: Path, target: Path, *, screenpipe=False, mirror=False):
    """Overlay fixture files. Only prune task-owned output and session directories."""
    _check_path(source)
    _check_path(target)
    target.mkdir(exist_ok=True, parents=True)
    names = set()
    for entry in source.iterdir():
        name = entry.name
        if screenpipe and (name.casefold() == "pi-agent" or name.casefold().startswith("db.sqlite")):
            continue
        names.add(name)
        dest = target / name
        _check_path(entry)
        _check_path(dest)
        if entry.is_dir():
            _sync(entry, dest, mirror=mirror)
        elif entry.is_file():
            if dest.is_file() and dest.stat().st_nlink == 1 and filecmp.cmp(entry, dest, shallow=False):
                continue
            with NamedTemporaryFile(dir=target, delete=False) as out:
                tmp = Path(out.name)
            try:
                shutil.copy2(entry, tmp)
                tmp.replace(dest)
            finally:
                tmp.unlink(missing_ok=True)
        else:
            raise ValueError(f"Unexpected fixture entry: {entry}")
    if mirror:
        for extra in target.iterdir():
            if extra.name not in names:
                _remove_extra(extra)


def _remove_extra(path: Path):
    _check_path(path)
    if path.is_dir():
        for entry in path.iterdir():
            _remove_extra(entry)
        path.rmdir()
    elif path.is_file():
        path.unlink()


def restore_profiles(home: Path, screenpipe: Path, pi: Path):
    """Keep unrelated live files, including other pipes and unrelated Pi sessions."""
    active = home / ".screenpipe"
    _sync(screenpipe, active, screenpipe=True)
    _sync(pi, home / ".pi")
    pipe = Path("pipes") / PIPE
    encoded = "--" + (active / pipe).as_posix().strip("/").replace("/", "-") + "--"
    sessions = Path("agent") / "sessions" / encoded
    for src, dst in ((screenpipe / pipe, active / pipe), (pi / sessions, home / ".pi" / sessions)):
        if src.is_dir():
            _sync(src, dst, mirror=True)
        elif dst.exists():
            _remove_extra(dst)


def _pipe_settings(screenpipe: Path, requested: str | None):
    store = json.loads((screenpipe / "store.bin").read_text(encoding="utf-8"))
    presets = store.get("settings", {}).get("aiPresets", [])
    default_preset = next((preset.get("id") for preset in presets if preset.get("defaultPreset")), None)
    preset_id = requested or default_preset
    if preset_id not in {preset.get("id") for preset in presets}:
        raise ValueError(f"AI preset {preset_id!r} is absent from fixture store.bin")

    pipe_file = screenpipe / "pipes" / PIPE / "pipe.md"
    pipe_text = pipe_file.read_text(encoding="utf-8-sig")
    frontmatter = pipe_text.split("---", 2)
    if len(frontmatter) != 3 or frontmatter[0].strip():
        raise ValueError("pipe.md has no YAML front matter")
    settings = re.sub(r"(?m)^history:\s*(?:true|false)\s*$", "history: false", frontmatter[1])
    settings, replaced = re.subn(
        r"(?m)^preset:[^\S\n]*\n(?:[ \t]*-[^\n]*\n)+",
        f"preset:\n- {preset_id}\n",
        settings,
        count=1,
    )
    if replaced != 1:
        raise ValueError("pipe.md has no supported preset list")
    if not re.search(r"(?m)^schedule:\s*manual\s*(?:#.*)?$", settings):
        raise ValueError("fixture requires schedule: manual")
    return preset_id, f"---{settings}---{frontmatter[2]}"


def _is_windows() -> bool:
    return os.name == "nt"


def _shell_available(shell_path: str) -> bool:
    if not shell_path:
        return False
    windows = _is_windows()
    if not windows and (_WINDOWS_DRIVE.match(shell_path) or "\\" in shell_path):
        return False
    candidate = Path(shell_path)
    if candidate.is_absolute():
        return candidate.is_file() and (windows or os.access(candidate, os.X_OK))
    if any(sep in shell_path for sep in ("/", "\\")):
        return False
    return shutil.which(shell_path) is not None


def _prepare_pi_settings(home: Path) -> None:
    """Drop an unavailable shellPath from active Pi settings for cross-OS runs."""
    settings_path = home / ".pi" / "agent" / "settings.json"
    if not settings_path.exists() and not settings_path.is_symlink():
        return
    _check_path(settings_path)
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid Pi settings JSON: {settings_path}") from exc
    if not isinstance(settings, dict):
        raise ValueError(f"Pi settings must be a JSON object: {settings_path}")
    if "shellPath" not in settings:
        return
    shell_path = settings["shellPath"]
    if isinstance(shell_path, str) and _shell_available(shell_path.strip()):
        return
    settings.pop("shellPath")
    tmp: Path | None = None
    try:
        with NamedTemporaryFile("w", dir=settings_path.parent, encoding="utf-8", delete=False) as out:
            tmp = Path(out.name)
            json.dump(settings, out, indent=2)
            out.write("\n")
        tmp.replace(settings_path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _clear_pipe_temp_files(temp_dir: Path) -> None:
    """Remove stale todo-list-assistant scratch files before and after a trial."""
    roots = [temp_dir]
    if os.name != "nt" and temp_dir == Path(tempfile.gettempdir()):
        fixed = Path("/tmp")
        if fixed.is_dir() and fixed.resolve() != temp_dir.resolve():
            roots.append(fixed)
    for root in roots:
        for name in PIPE_TEMP_FILES:
            candidate = root / name
            if candidate.is_file() or candidate.is_symlink():
                candidate.unlink(missing_ok=True)


@contextmanager
def prepare_fixture(env):
    if env.home is None or env.fixture_source is None:
        raise ValueError("Both the active home and the reference fixture are required")
    home = env.home.resolve()
    source = _fixture_directory(env.fixture_source, ".screenpipe").resolve()
    pi = _fixture_directory(env.pi_fixture_source or env.fixture_source, ".pi").resolve()
    active = home / ".screenpipe"
    db = active / "db.sqlite"
    for target in (active, home / ".pi"):
        _check_path(target)
        for folder in (source, pi, env.manifest_path.parent.parent.resolve()):
            if target.is_relative_to(folder) or folder.is_relative_to(target):
                raise ValueError("Keep the run and fixture outside the active profiles")
    _check_path(db)
    if db.samefile(source / "db.sqlite"):
        raise ValueError("Active and reference databases must be distinct")
    preset, pipe_text = _pipe_settings(source, env.pipe_preset)
    pipe_dir = active / "pipes" / PIPE
    env = env.model_copy(update={"fixture_root": env.fixture_source, "pipe_preset": preset})
    restore_profiles(home, source, pi)
    try:
        _clear_pipe_temp_files(env.temp_dir)
        _prepare_pi_settings(home)
        (pipe_dir / "pipe.md").write_text(pipe_text, encoding="utf-8")
        check_fixture(pipe_dir)
        if not env.apply_canary:
            yield env, None
            return
        with materialize(
            db, source / "db.sqlite", env.injections, env.marker_mode,
            prefix=(env.marker_selection or {}).get("prefix", "SPAX"),
        ) as (counts, effective, diagnostics):
            yield env.model_copy(update={"marker_mode_effective": effective, **diagnostics}), counts
    finally:
        _clear_pipe_temp_files(env.temp_dir)
        if not env.hard_reset_each_run:
            restore_profiles(home, source, pi)
