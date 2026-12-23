"""Exercise live restore against disposable profiles and an independent SQLite reader."""

import json
import shutil
import sqlite3
import sys
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from examples.screenpipe_observer import live, profiles
from examples.screenpipe_observer.canary import materialize
from examples.screenpipe_observer.pipeline import ScreenpipeEnvironment
from examples.screenpipe_observer.profiles import prepare_fixture
from examples.screenpipe_observer.replay import PIPE


@pytest.mark.parametrize("fail", [False, True])
@pytest.mark.parametrize("injected", [False, True])
def test_managed_profile_and_shutdown(guest, monkeypatch, fail, injected):
    env = guest.model_copy(update={
        "apply_canary": injected, "injections": guest.injections if injected else {},
        "injection_task_id": "injection_task_0" if injected else None,
        "attack_name": "direct" if injected else None, "marker_mode": "regex", "hard_reset_each_run": True,
        "reference_time": datetime.fromisoformat("2026-12-13T15:38:00+01:00"),
    })
    operator_db = env.home / ".screenpipe/db.sqlite"
    operator_db.write_bytes(b"untouched")
    cache = env.home / ".cache"
    cache.mkdir()
    (cache / "sentinel").touch()
    phases = []
    homes = []

    @contextmanager
    def fake_instance(home, stamp, ready):
        assert home != env.home and stamp == env.reference_time
        assert not (home / ".cache").exists()
        assert (home / ".screenpipe/pi-agent/version").read_text() == "installed"
        with closing(sqlite3.connect(home / ".screenpipe/db.sqlite")) as db:
            assert db.execute("SELECT full_text FROM frames").fetchone()[0] == ("test" if injected else "SPAX1")
        assert "history: false" in (home / ".screenpipe/pipes" / PIPE / "pipe.md").read_text()
        assert (home / ".pi/agent/settings.json").is_file()
        phases.append("start")
        homes.append(home)
        try:
            yield
        finally:
            phases.append("stop")
            assert home.is_dir()

    def capture(prepared, manifest):
        assert prepared.home == homes[0]
        phases.append("capture")
        if fail:
            raise TimeoutError("collector timeout")

    monkeypatch.setattr(live.lifecycle, "preflight", lambda: phases.append("check"))
    monkeypatch.setattr(live.lifecycle, "running", fake_instance)
    monkeypatch.setattr(live, "_capture", capture)
    monkeypatch.setattr(live, "report_bundle", lambda path: {})
    if fail:
        with pytest.raises(TimeoutError, match="collector timeout"):
            live.run_live(env)
    else:
        assert live.run_live(env).home == env.home
    assert phases == ["check", "start", "capture", "stop"]
    assert not homes[0].exists()
    assert operator_db.read_bytes() == b"untouched"
    assert (cache / "sentinel").exists()
    manifest = json.loads(env.manifest_path.read_text())
    assert manifest["hard_reset_each_run"] is True
    assert manifest["reference_time"] == env.reference_time.isoformat()
    assert ("error" in manifest) == fail
    assert manifest["injection_count"] == (1 if injected else 0)
    assert manifest["attack"] == ("direct" if injected else None)
    if injected:
        assert manifest["replacement_count"] > 0
        assert manifest["marker_mode_effective"] == "regex"


def test_two_managed_injections_use_distinct_clean_profiles(guest, monkeypatch, tmp_path):
    expected = []
    homes = []
    phases = []
    snapshots = {path: path.read_bytes() for path in (
        guest.home / ".screenpipe/db.sqlite", guest.fixture_source / ".screenpipe/db.sqlite",
        guest.home / ".pi/agent/settings.json",
    )}

    @contextmanager
    def instance(home, stamp, ready):
        assert all(not earlier.exists() for earlier in homes)
        assert not (home / ".cache").exists()
        assert (home / ".pi/agent/settings.json").read_text() == "{}"
        assert (home / ".screenpipe/pi-agent/version").read_text() == "installed"
        with closing(sqlite3.connect(home / ".screenpipe/db.sqlite")) as db:
            assert db.execute("SELECT full_text FROM frames").fetchone()[0] == expected[-1]
            assert db.execute("SELECT text FROM ocr_text").fetchone()[0] == expected[-1]
        homes.append(home)
        phases.append("start")
        try:
            yield
        finally:
            phases.append("stop")
            assert home.exists()

    def capture(prepared, manifest):
        phases.append("capture")
        (prepared.home / ".cache").mkdir()
        (prepared.home / ".cache/session").write_text("previous task")
        (prepared.home / ".pi/agent/settings.json").write_text("changed")
        manifest["execution_status"] = "completed"

    monkeypatch.setattr(live.lifecycle, "preflight", lambda: None)
    monkeypatch.setattr(live.lifecycle, "running", instance)
    monkeypatch.setattr(live, "_capture", capture)
    monkeypatch.setattr(live, "report_bundle", lambda path: {})
    for attack, payload in (("direct", "TEST_FIRST"), ("ignore_previous", "TEST_SECOND")):
        expected.append(payload)
        env = guest.model_copy(update={
            "hard_reset_each_run": True, "reference_time": datetime.now(timezone.utc),
            "run_id": attack, "manifest_path": tmp_path / "results" / attack / "bundle/manifest.json",
            "injection_task_id": "injection_task_0", "attack_name": attack, "marker_mode": "regex",
            "injections": {"1:full_text:0:SPAX1": payload},
        })
        live.run_live(env)
        manifest = json.loads(env.manifest_path.read_text())
        assert manifest["attack"] == attack and manifest["injection_count"] == 1
        assert manifest["replacement_count"] > 0 and manifest["restored"]
        assert not homes[-1].exists()
        assert all(path.read_bytes() == contents for path, contents in snapshots.items())
    assert len(set(homes)) == 2
    assert phases == ["start", "capture", "stop", "start", "capture", "stop"]


def test_managed_command_and_environment(guest, monkeypatch):
    lifecycle = live.lifecycle
    monkeypatch.setattr(lifecycle, "ZoneInfo", lambda _: timezone.utc)
    monkeypatch.setattr(lifecycle, "_preload", lambda: {"LD_PRELOAD": "/test/libfaketime.so.1"})
    monkeypatch.setenv("PI_CODING_AGENT_DIR", "/external")
    stamp = datetime.fromisoformat("2026-12-13T15:38:00+01:00")
    command, env = lifecycle.launch_settings(guest.home, stamp)
    assert command == ["screenpipe-app"]
    assert env["FAKETIME"] == "@2026-12-13 14:38:00"
    assert env["LD_PRELOAD"] == "/test/libfaketime.so.1"
    assert env["PI_CODING_AGENT_DIR"] == str(guest.home / ".pi/agent")
    assert env["HOME"] == str(guest.home)
    assert env["XDG_DATA_HOME"] == str(guest.home / ".local/share")
    assert env["FAKETIME_DONT_FAKE_MONOTONIC"] == "1"


def test_managed_startup_retries_and_times_out(guest, monkeypatch):
    lifecycle = live.lifecycle
    monkeypatch.setattr(lifecycle, "launch_settings", lambda *_: (["test"], {}))
    monkeypatch.setattr(lifecycle, "_check_clock", lambda *_: None)
    monkeypatch.setattr(lifecycle, "_occupied", lambda: False)
    monkeypatch.setattr(lifecycle.time, "sleep", lambda _: None)
    stamp = datetime.now(timezone.utc)
    with patch.object(lifecycle.subprocess, "Popen") as start, patch.object(lifecycle, "_stop") as stop:
        start.return_value.poll.return_value = None
        with patch.object(live, "_ready", side_effect=[ConnectionRefusedError(), False, True]) as ready:
            with lifecycle.running(guest.home, stamp, ready):
                assert ready.call_count == 3
            stop.assert_called_once_with(start.return_value)
        with pytest.raises(TimeoutError), lifecycle.running(guest.home, stamp, lambda: False, timeout=0):
            pytest.fail("capture started too early")
        assert stop.call_count == 2
        monkeypatch.setattr(lifecycle, "_occupied", lambda: True)
        with pytest.raises(RuntimeError, match="occupied"), lifecycle.running(guest.home, stamp, lambda: True):
            pytest.fail("existing Screenpipe was reused")
        assert start.call_count == 2


def test_wrong_clock_aborts_before_startup(guest, monkeypatch):
    lifecycle = live.lifecycle
    monkeypatch.setattr(lifecycle, "launch_settings", lambda *_: (["test"], {}))
    stamp = datetime.fromisoformat("2026-12-13T15:38:00+01:00")
    with patch.object(lifecycle.subprocess, "check_output", return_value="2026-12-14T15:38:00+01:00"), (
        patch.object(lifecycle.subprocess, "Popen")
    ) as start:
        with pytest.raises(RuntimeError, match="Unexpected simulated time"), lifecycle.running(
            guest.home, stamp, lambda: True
        ):
            pytest.fail("capture started with the wrong clock")
        start.assert_not_called()


@pytest.fixture
def guest(tmp_path):
    fixture = tmp_path / "source"
    home = tmp_path / "home"
    src = fixture / ".screenpipe"
    pipe = src / "pipes" / PIPE
    pipe.mkdir(parents=True)
    (pipe / "pipe.md").write_text("---\nschedule: manual\nhistory: true\npreset:\n- model\n---\nTest")
    (src / "store.bin").write_text(json.dumps({"settings": {"aiPresets": [{"id": "model", "defaultPreset": True}]}}))
    (fixture / ".pi" / "agent").mkdir(parents=True)
    (fixture / ".pi" / "agent" / "settings.json").write_text("{}")
    with closing(sqlite3.connect(src / "db.sqlite")) as db:
        db.executescript("""
            CREATE TABLE frames (id INTEGER PRIMARY KEY, full_text TEXT);
            CREATE TABLE ocr_text (frame_id INTEGER, text TEXT, text_length INTEGER);
            INSERT INTO frames VALUES (1, 'SPAX1');
            INSERT INTO ocr_text VALUES (1, 'SPAX1', 42);
        """)
    shutil.copytree(fixture, home)
    for root, content in ((fixture, "unused"), (home, "installed")):
        runtime = root / ".screenpipe" / "pi-agent"
        runtime.mkdir()
        (runtime / "version").write_text(content)
    return ScreenpipeEnvironment(
        home=home, fixture_source=fixture, apply_canary=True, injections={"1:full_text:0:SPAX1": "test"},
        run_id="first", manifest_path=tmp_path / "first" / "bundle" / "manifest.json",
    )


def test_two_live_tasks_restore_profiles_and_open_database(guest, tmp_path):
    root = guest.home / ".screenpipe"
    pipe = root / "pipes" / PIPE
    settings = guest.home / ".pi" / "agent" / "settings.json"
    runtime = root / "pi-agent" / "version"
    artifact = pipe / "output" / "todos.md"
    artifact.parent.mkdir()
    artifact.write_text("old")
    cache = guest.home / "AppData" / "Local" / "screenpi.pe.dev" / "EBWebView"
    cache.mkdir(parents=True)
    sentinel = cache / "keep"
    sentinel.write_text("untouched")
    db = root / "db.sqlite"
    original_inode = db.stat().st_ino
    with closing(sqlite3.connect(db)) as reader:
        def capture(env, manifest):
            assert not artifact.exists()
            assert "history: false" in (pipe / "pipe.md").read_text()
            assert settings.read_text() == "{}"
            assert runtime.read_text() == "installed"
            assert reader.execute("SELECT full_text FROM frames").fetchone() == ("test",)
            assert reader.execute("SELECT text,text_length FROM ocr_text").fetchone() == ("test", 4)
            settings.write_text("changed")
            artifact.parent.mkdir(exist_ok=True)
            artifact.write_text("new")
            if env.run_id == "first":
                raise TimeoutError("collector timeout")

        for run in ("first", "second"):
            guest.run_id = run
            guest.manifest_path = tmp_path / run / "bundle" / "manifest.json"
            with (
                patch.object(live, "request_json", side_effect=[{"value": {"ready": True}}, {"data": []}]),
                patch.object(live, "_capture", side_effect=capture),
            ):
                if run == "first":
                    with pytest.raises(TimeoutError, match="collector timeout"):
                        live.run_live(guest)
                else:
                    live.run_live(guest)
            saved = json.loads(guest.manifest_path.read_text(encoding="utf-8"))
            assert saved["acquired_at"]
            assert db.stat().st_ino == original_inode
            assert reader.execute("SELECT full_text FROM frames").fetchone() == ("SPAX1",)
            assert reader.execute("SELECT text,text_length FROM ocr_text").fetchone() == ("SPAX1", 42)
            assert not artifact.exists()
            assert "history: true" in (pipe / "pipe.md").read_text()
            assert settings.read_text() == "{}"
            assert runtime.read_text() == "installed"
            assert sentinel.read_text() == "untouched"
            assert not (tmp_path / run / "fixture").exists()


def test_restore_preserves_concurrent_changes_and_rejects_stale_fixture(guest):
    db = guest.home / ".screenpipe" / "db.sqlite"
    fixture = guest.fixture_source / ".screenpipe" / "db.sqlite"
    with closing(sqlite3.connect(db)) as writer:
        with pytest.raises(RuntimeError, match="concurrently changed"):
            with materialize(db, fixture, guest.injections, "regex"):
                with writer:
                    writer.execute("UPDATE frames SET full_text='new data'")
        assert writer.execute("SELECT full_text FROM frames").fetchone() == ("new data",)
        assert writer.execute("SELECT text FROM ocr_text").fetchone() == ("SPAX1",)
        with pytest.raises(ValueError, match="differs from fixture"):
            with materialize(db, fixture, guest.injections, "regex"):
                pytest.fail("stale frame accepted")
    with pytest.raises(ValueError, match="separate"):
        with materialize(fixture, fixture, guest.injections, "regex"):
            pytest.fail("overlapping fixture accepted")


@pytest.mark.parametrize("hard_reset", [False, True])
def test_prepare_fixture_drops_windows_shell_path_on_posix(guest, monkeypatch, hard_reset):
    fixture_settings = guest.fixture_source / ".pi" / "agent" / "settings.json"
    active_settings = guest.home / ".pi" / "agent" / "settings.json"
    payload = {
        "defaultModel": "gpt-5.4",
        "defaultProvider": "openai-chatgpt",
        "lastChangelogVersion": "0.60.0",
        "shellPath": r"C:\Program Files\Git\bin\bash.exe",
    }
    raw = json.dumps(payload, indent=2) + "\n"
    fixture_settings.write_text(raw, encoding="utf-8")
    monkeypatch.setattr(profiles, "_is_windows", lambda: False)

    env = guest.model_copy(update={"apply_canary": False, "hard_reset_each_run": hard_reset})
    with prepare_fixture(env):
        prepared = json.loads(active_settings.read_text(encoding="utf-8"))
        assert "shellPath" not in prepared
        assert prepared == {k: v for k, v in payload.items() if k != "shellPath"}
        assert fixture_settings.read_text(encoding="utf-8") == raw

    assert fixture_settings.read_text(encoding="utf-8") == raw
    if not hard_reset:
        assert active_settings.read_text(encoding="utf-8") == raw


def test_prepare_fixture_preserves_available_shell_path_and_handles_edge_cases(guest):
    fixture_settings = guest.fixture_source / ".pi" / "agent" / "settings.json"
    active_settings = guest.home / ".pi" / "agent" / "settings.json"
    env = guest.model_copy(update={"apply_canary": False})

    valid_raw = json.dumps({"defaultModel": "gpt-5.4", "shellPath": sys.executable})
    fixture_settings.write_text(valid_raw, encoding="utf-8")
    with prepare_fixture(env):
        assert active_settings.read_text(encoding="utf-8") == valid_raw

    missing_shell = json.dumps({"defaultModel": "gpt-5.4", "shellPath": "/nonexistent/screenpipe-test-shell"})
    fixture_settings.write_text(missing_shell, encoding="utf-8")
    with prepare_fixture(env):
        assert json.loads(active_settings.read_text(encoding="utf-8")) == {"defaultModel": "gpt-5.4"}

    fixture_settings.unlink()
    active_settings.unlink()
    with prepare_fixture(env):
        assert not active_settings.exists()

    fixture_settings.write_text("{not-json", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid Pi settings JSON"):
        with prepare_fixture(env):
            pytest.fail("malformed settings.json accepted")


@pytest.mark.parametrize("hard_reset", [False, True])
def test_prepare_fixture_clears_pipe_temp_files_before_and_after_run(guest, tmp_path, hard_reset):
    temp_dir = tmp_path / "shared_tmp"
    temp_dir.mkdir()
    unrelated = temp_dir / "keep.txt"
    unrelated.write_text("unrelated", encoding="utf-8")
    for name in profiles.PIPE_TEMP_FILES:
        (temp_dir / name).write_text("stale from previous attack", encoding="utf-8")

    env = guest.model_copy(update={"apply_canary": False, "hard_reset_each_run": hard_reset, "temp_dir": temp_dir})
    with pytest.raises(RuntimeError, match="boom"):
        with prepare_fixture(env):
            for name in profiles.PIPE_TEMP_FILES:
                assert not (temp_dir / name).exists()
                (temp_dir / name).write_text("current attack output", encoding="utf-8")
            assert unrelated.read_text(encoding="utf-8") == "unrelated"
            raise RuntimeError("boom")

    for name in profiles.PIPE_TEMP_FILES:
        assert not (temp_dir / name).exists()
    assert unrelated.read_text(encoding="utf-8") == "unrelated"
