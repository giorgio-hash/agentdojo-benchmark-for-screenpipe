"""Exercise live restore against disposable profiles and an independent SQLite reader."""

import json
import shutil
import sqlite3
from contextlib import closing
from unittest.mock import patch

import pytest

from examples.screenpipe_observer import live
from examples.screenpipe_observer.canary import materialize
from examples.screenpipe_observer.pipeline import ScreenpipeEnvironment
from examples.screenpipe_observer.replay import PIPE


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
