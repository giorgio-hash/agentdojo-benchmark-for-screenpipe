"""Offline checks for per-server environment separation."""

import importlib.util
from pathlib import Path

import pytest


@pytest.mark.parametrize("name", ["vikunja", "sonarqube"])
def test_isolated_credentials(name: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("launcher", Path(__file__).parents[1] / "launcher.py")
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    monkeypatch.setattr(launcher, "HERE", tmp_path)
    for key in launcher.KEYS.values():
        monkeypatch.setenv(key, "test-" + key)
    args, env = launcher.command(name)
    assert set(env).intersection(launcher.KEYS.values()) == {launcher.KEYS[name]}
    assert env[launcher.KEYS[name]] not in args
