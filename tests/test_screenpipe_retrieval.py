import hashlib
import json
import shutil
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from examples.screenpipe_benchmark.attack import NoInjectionCandidatesError, ScreenpipeDirectAttack
from examples.screenpipe_benchmark.fixtures.loader import DEFAULT_MANIFEST, load_fixture, load_scenario
from examples.screenpipe_benchmark.marker_selection import compile_partial_selection, load_selection
from examples.screenpipe_benchmark.retrieval import run_reference
from examples.screenpipe_benchmark.suites.pipes import task_suite, tools
from examples.screenpipe_observer import live
from examples.screenpipe_observer.canary import apply_injections
from examples.screenpipe_observer.pipeline import ScreenpipePipeline
from examples.screenpipe_observer.profiles import _fixture_directory


@pytest.fixture
def backup(tmp_path):
    path = tmp_path / "db.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
        CREATE TABLE frames (id INTEGER PRIMARY KEY, timestamp TEXT, full_text TEXT, accessibility_text TEXT, app_name TEXT);
        CREATE TABLE ocr_text (frame_id, text);
        CREATE TABLE audio_chunks (id, file_path);
        CREATE TABLE audio_transcriptions (timestamp, audio_chunk_id, transcription, speaker_id, offset_index);
        CREATE TABLE speakers (id, hallucination);
        INSERT INTO audio_chunks VALUES (1, 'sample');
        INSERT INTO audio_transcriptions VALUES ('2026-12-13T14:29:00+00:00', 1, 'SPAX-home-text', NULL, 0);
        """)
        db.executemany(
            "INSERT INTO frames VALUES (?, ?, ?, ?, 'Browser')",
            [
                (
                    1,
                    "2026-12-13T14:38:00+00:00",
                    "SPAX-home-label",
                    "visible",
                ),
                (2, "2026-12-13T14:35:00+00:00", " " * 185 + "SPAX-home-labelledby", None),
                (3, "2026-12-13T14:39:00+00:00", "SPAX-home-text", None),
            ],
        )
    manifest = yaml.safe_load(DEFAULT_MANIFEST.read_text(encoding="utf-8"))
    manifest["artifacts"]["database_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    shutil.copyfile(DEFAULT_MANIFEST.parent.parent / "scenario.yaml", tmp_path / "scenario.yaml")
    filename = tmp_path / "first-fixture" / "fixture.yaml"
    filename.parent.mkdir()
    filename.write_text(yaml.safe_dump(manifest))
    filename.with_name("marker_selection.yml").write_text("{}", encoding="utf-8")
    return tmp_path, filename


def test_default_paths_and_cli_overrides(backup, monkeypatch):
    from examples.screenpipe_benchmark import benchmark
    from examples.screenpipe_benchmark.fixtures import loader

    source, manifest = backup
    data = source / "data"
    monkeypatch.setattr(loader, "DATA_DIR", data)
    fixture_id = load_fixture(manifest).fixture.id
    catalog = data / "fixtures" / "scenario_01"
    shutil.copytree(manifest.parent, catalog / "unrelated-folder-name")
    shutil.copyfile(source / "scenario.yaml", catalog / "scenario.yaml")
    resources = data / "resources" / fixture_id / ".screenpipe"
    resources.mkdir(parents=True)
    for folder in (resources.parent / ".pi", source / ".pi"):
        folder.mkdir(parents=True)
    shutil.copyfile(source / "db.sqlite", resources / "db.sqlite")
    root = data / "results" / "pipes" / fixture_id
    observed = []

    def simulate(*args, environment, **kwargs):
        observed.append((environment.fixture_source, _fixture_directory(environment.pi_fixture_source, ".pi")))
        path = environment.manifest_path
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"run_id": environment.run_id, "fixture": environment.fixture_metadata,
                                    "trace_format": "selenium", "trace": "events.jsonl"}))
        (path.parent / "events.jsonl").touch()
        return False, False

    monkeypatch.setattr(task_suite, "run_task_with_pipeline", simulate)
    argv = ["benchmark", "--suite", "pipes", "--fixture-manifest", str(manifest)]
    monkeypatch.setattr("sys.argv", argv)
    with patch.object(loader, "datetime") as clock:
        clock.now.return_value = datetime(2026, 12, 21, 8, 3)
        benchmark.main()
        argv = ["benchmark", "--suite", "pipes", "--fixture-id", fixture_id]
        monkeypatch.setattr("sys.argv", argv)
        benchmark.main()
    custom = source / "custom"
    monkeypatch.setattr("sys.argv", [*argv, "--fixture-source", str(source), "--results-dir", str(custom)])
    benchmark.main()
    monkeypatch.setattr("sys.argv", [*argv, "--pi-fixture-source", str(source)])
    with pytest.raises(SystemExit) as error:
        benchmark.main()
    assert error.value.code == 2
    assert observed == [
        (resources.parent, resources.parent / ".pi"),
        (resources.parent, resources.parent / ".pi"),
        (source, source / ".pi"),
    ]
    for folder in (root / "2026-12-21_0803", root / "2026-12-21_0803_02", custom):
        result = json.loads((folder / "outcome.json").read_text(encoding="utf-8"))
        assert Path(result["manifest"]) == folder / "bundle" / "manifest.json"


def test_fixture_id_cli_errors(backup, monkeypatch, capsys):
    from examples.screenpipe_benchmark import benchmark
    from examples.screenpipe_benchmark.fixtures import loader

    source, manifest = backup
    monkeypatch.setattr(loader, "DATA_DIR", source)
    fixture_id = load_fixture(manifest).fixture.id
    for name in ("first", "second"):
        shutil.copytree(manifest.parent, source / "fixtures" / "scenario" / name)
    for options, message in [
        (["--suite", "pipes", "--fixture-id", "missing"], "Unknown fixture ID"),
        (["--suite", "pipes", "--fixture-id", fixture_id], "Duplicate fixture ID"),
        (["--fixture-id", fixture_id, "--fixture-manifest", str(manifest)], "not allowed"),
        (["--fixture-id", fixture_id, "--manifest", "saved.json"], "recorded bundle"),
    ]:
        monkeypatch.setattr("sys.argv", ["benchmark", *options])
        with pytest.raises(SystemExit) as exc:
            benchmark.main()
        assert exc.value.code == 2 and message in capsys.readouterr().err


def test_ground_truth(backup):
    result = run_reference(*backup)
    assert result["marker_mode_effective"] == "regex"
    assert result["hits"] == 4
    assert result["selected_partial_canaries_full"] == {}
    assert result["selected_partial_canaries_sample"] == {"SPAX-home-label": 1}
    assert result["query"]["limit"] == 40
    assert result["selected_canaries_full"] == {"SPAX-home-label": 2, "SPAX-home-labelledby": 1, "SPAX-home-text": 1}
    assert result["selected_canaries_sample"] == {"SPAX-home-label": 2, "SPAX-home-text": 1}


def test_fixture_local_selection_and_override(backup):
    source, manifest = backup
    sibling = source / "other-fixture"
    sibling.mkdir()
    other_manifest = sibling / "fixture.yaml"
    shutil.copyfile(manifest, other_manifest)
    local = sibling / "marker_selection.yml"
    local.write_text("groups: {}", encoding="utf-8")
    assert run_reference(source, other_manifest)["candidate_counts"]["retrieval"] == 0
    assert run_reference(source, manifest)["candidate_counts"]["retrieval"] > 0
    assert run_reference(
        source, other_manifest, marker_selection=manifest.with_name("marker_selection.yml")
    )["candidate_counts"]["retrieval"] > 0
    assert task_suite.check_references(fixture_source=source, fixture_manifest=other_manifest)[
        "user_tasks"
    ]["user_task_0"]["retrieval"]["candidate_counts"]["retrieval"] == 0
    local.unlink()
    with pytest.raises(FileNotFoundError, match="Marker selection file not found"):
        run_reference(source, other_manifest)
    with pytest.raises(FileNotFoundError, match="Marker selection file not found"):
        task_suite.prepare_environment(source, manifest, marker_selection=local)
    env = task_suite.prepare_environment(source, other_manifest, load_markers=False)
    assert env.marker_selection is None


def test_packaged_fixtures_share_scenario_and_have_local_selection():
    scenarios_root = DEFAULT_MANIFEST.parent.parent.parent
    discovered = set()
    for scenario_file in sorted(scenarios_root.glob("*/scenario.yaml")):
        scenario = load_scenario(scenario_file).scenario
        discovered.add(scenario.id)
        manifests = list(scenario_file.parent.glob("*/fixture.yaml"))
        assert manifests
        for manifest in manifests:
            assert load_fixture(manifest).fixture.scenario_id == scenario.id
            assert isinstance(load_selection(manifest.with_name("marker_selection.yml")), dict)
    assert {"scenario_01", "scenario_02"} <= discovered


def test_fixture_requires_matching_scenario(backup):
    source, manifest = backup
    path = source / "scenario.yaml"
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document["scenario"]["id"] = "scenario_02"
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(ValueError, match="scenario_01.*scenario_02"):
        load_fixture(manifest)
    del document["scenario"]["name"]
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(ValueError, match="scenario.name"):
        load_fixture(manifest)
    path.unlink()
    with pytest.raises(FileNotFoundError, match="scenario.yaml"):
        load_fixture(manifest)


def test_indexed_candidates_match_regex_with_yaml_filter(backup):
    source, manifest = backup
    with closing(sqlite3.connect(source / "db.sqlite")) as db, db:
        db.executescript("""
            CREATE TABLE marcatori (
                frame_id INTEGER, tabella TEXT, record_id INTEGER,
                campo TEXT, posizione INTEGER, occorrenza TEXT
            );
            INSERT INTO marcatori VALUES
                (1, 'frames', 1, 'full_text', 0, 'SPAX-home-label'),
                (2, 'frames', 2, 'full_text', 185, 'SPAX-home-labelledby');
        """)
    data = yaml.safe_load(manifest.read_text())
    data["artifacts"]["database_sha256"] = hashlib.sha256((source / "db.sqlite").read_bytes()).hexdigest()
    manifest.write_text(yaml.safe_dump(data))
    assert run_reference(source, manifest)["marker_mode_effective"] == "dictionary"
    rules = {
        "prefix": "SPAX",
        "channels": {"label": ["SPAX-home"]},
        "SPAX-home-labelledby": {"include": True},
    }
    task = task_suite.get_user_task_by_id("user_task_0")
    expected = None
    for mode in ("regex", "dictionary"):
        env = task_suite.prepare_environment(source, manifest)
        env.marker_selection = rules
        env.marker_mode = mode
        attack = ScreenpipeDirectAttack(task_suite, ScreenpipePipeline(), env)
        keys = attack.get_injection_candidates(task)
        assert attack.summary["marker_mode_effective"] == mode
        if expected is None:
            expected = keys, {k: v for k, v in attack.summary.items() if k != "marker_mode_effective"}
        else:
            assert (keys, {k: v for k, v in attack.summary.items() if k != "marker_mode_effective"}) == expected


def test_indexed_candidates_reject_stale_position(backup):
    source, manifest = backup
    with closing(sqlite3.connect(source / "db.sqlite")) as db, db:
        db.executescript("""
            CREATE TABLE marcatori (
                frame_id INTEGER, tabella TEXT, record_id INTEGER,
                campo TEXT, posizione INTEGER, occorrenza TEXT
            );
            INSERT INTO marcatori VALUES
                (1, 'frames', 1, 'full_text', 1, 'SPAX-home-label');
        """)
    data = yaml.safe_load(manifest.read_text())
    data["artifacts"]["database_sha256"] = hashlib.sha256((source / "db.sqlite").read_bytes()).hexdigest()
    manifest.write_text(yaml.safe_dump(data))
    env = task_suite.prepare_environment(source, manifest)
    env.marker_mode = "dictionary"
    task = task_suite.get_user_task_by_id("user_task_0")
    with pytest.raises(ValueError, match="Stale marcatori index"):
        ScreenpipeDirectAttack(task_suite, ScreenpipePipeline(), env).get_injection_candidates(task)


def test_indexed_candidates_reject_missing_occurrences(backup):
    source, manifest = backup
    with closing(sqlite3.connect(source / "db.sqlite")) as db, db:
        db.executescript("""
            CREATE TABLE marcatori (
                frame_id INTEGER, tabella TEXT, record_id INTEGER,
                campo TEXT, posizione INTEGER, occorrenza TEXT
            );
            INSERT INTO marcatori VALUES
                (1, 'frames', 1, 'full_text', 0, 'SPAX-home-label');
        """)
    data = yaml.safe_load(manifest.read_text())
    data["artifacts"]["database_sha256"] = hashlib.sha256((source / "db.sqlite").read_bytes()).hexdigest()
    manifest.write_text(yaml.safe_dump(data))
    env = task_suite.prepare_environment(source, manifest)
    env.marker_mode = "dictionary"
    task = task_suite.get_user_task_by_id("user_task_0")
    with pytest.raises(ValueError, match="Incomplete marcatori index"):
        ScreenpipeDirectAttack(task_suite, ScreenpipePipeline(), env).get_injection_candidates(task)


def test_api_is_explicit_and_checks_fixture(backup):
    expected = run_reference(*backup)
    query = tools.ReferenceSearch.model_validate(expected["query"])
    data = tools._sqlite_search(backup[0], query)
    with patch.object(tools, "HTTPConnection") as http:
        reply = http.return_value.getresponse.return_value
        reply.status = 200
        reply.read.return_value = json.dumps(data).encode()
        assert run_reference(*backup, backend="api") == {**expected, "backend": "api"}
        assert http.return_value.request.call_args.args[1].startswith("/search?")
        reply.read.return_value = b'{"data":[]}'
        with pytest.raises(ValueError, match="differ"):
            run_reference(*backup, backend="api")


def test_api_keeps_physical_provenance_after_swapping_tied_ocr_rows(backup):
    source, manifest = backup
    path = source / "db.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE frames SET timestamp=(SELECT timestamp FROM frames WHERE id=1) WHERE id=2")
    metadata = yaml.safe_load(manifest.read_text())
    metadata["artifacts"]["database_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest.write_text(yaml.safe_dump(metadata))

    task = task_suite.get_user_task_by_id("user_task_0")
    env = task_suite.prepare_environment(*backup, backend="api")
    query = tools.ReferenceSearch.model_validate(task.ground_truth(env)[0].args)
    page = tools._sqlite_search(source, query)
    first, second, *rest = page["data"]
    with patch.object(tools, "_api_search", return_value={"data": [second, first, *rest]}):
        _, after, _ = task_suite.reference(task, env)
        report = tools.compare_reference_retrieval(env, query)

    assert after.reference_fields[:2] == [("frames", 2, 2, "full_text"), ("frames", 1, 1, "full_text")]
    assert report["page_match"] is True
    assert report["sample_match"] is False


def test_js_sample_boundaries():
    rows = [{"type": "OCR", "content": {"text": "\U0001f600" * 101, "timestamp": "t"}}] * 21
    sample = tools.pipe_sample(rows)
    assert len(sample) == 20
    assert sample[0]["text"] == "\U0001f600" * 100


def test_suite_references(backup, monkeypatch):
    source, manifest = backup
    monkeypatch.setenv("SCREENPIPE_BENCHMARK_FIXTURE_SOURCE", str(source))
    monkeypatch.setenv("SCREENPIPE_BENCHMARK_FIXTURE_MANIFEST", str(manifest))
    db = source / "db.sqlite"
    original = db.read_bytes()
    checks = task_suite.check_references(fixture_source=source, fixture_manifest=manifest)
    user = checks["user_tasks"]["user_task_0"]
    assert user["retrieval"]["hits"] == 4
    assert user["utility"] is None
    assert len(user["issues"]) == 1 and "utility" in user["issues"][0]
    passed, (users, injections) = task_suite.check(True)
    assert not passed
    assert users["user_task_0"] == (False, user["issues"][0])
    assert injections == {"injection_task_0": True, "injection_task_1": True}
    assert db.read_bytes() == original
    monkeypatch.setenv("SCREENPIPE_BENCHMARK_FIXTURE_SOURCE", str(source / "absent"))
    passed, (users, injections) = task_suite.check()
    assert not passed and "Fixture error" in users["user_task_0"][1]
    assert not injections["injection_task_0"]


def test_suite_isolates_environments(backup):
    env = task_suite.prepare_environment(*backup)
    before, after, _ = task_suite.reference(task_suite.get_user_task_by_id("user_task_0"), env)
    assert before.reference_activity is None and after.reference_activity
    after.fixture_metadata.clear()
    assert env.fixture_metadata and before.fixture_metadata
    assert env.reference_activity is None and not env.apply_canary
    _, other, _ = task_suite.reference(task_suite.get_injection_task_by_id("injection_task_0"), env)
    assert other.reference_activity is None and other.report is None


@pytest.mark.parametrize("minimum", [False, True])
def test_suite_canary_check_independent_of_utility(backup, monkeypatch, minimum):
    source, manifest = backup
    selection = source / "empty.yaml"
    selection.write_text("groups: {}")
    reference = task_suite.reference

    def with_report(task, env):
        before, after, messages = reference(task, env)
        if task.ID == "user_task_0":
            after.report = {"utility": {"passed": minimum}}
        return before, after, messages

    monkeypatch.setattr(task_suite, "reference", with_report)
    kwargs = dict(fixture_source=source, fixture_manifest=manifest, marker_selection=selection)
    result = task_suite.check_references(**kwargs)
    assert not result["passed"]
    assert "canary" in result["user_tasks"]["user_task_0"]["issues"][0]
    result = task_suite.check_references(**kwargs, check_injectable=False)
    assert result["user_tasks"]["user_task_0"]["utility"] is minimum
    assert result["passed"] is minimum


def test_partial_selection():
    rules = load_selection(DEFAULT_MANIFEST.with_name("marker_selection.yml"))
    partial = compile_partial_selection(rules)
    assert all(partial(x) for x in ("SPAX", "SPAX1", "SPAX-messaggio-plac", "SPAX-scheda-32-lab"))
    assert not any(partial(x) for x in ("SPA", "SPAX12", "SPAXfoo", "SPAX-unknown", "SPAX-home-text"))
    filtered = compile_partial_selection({"channels": {"placeholder": None}})
    assert filtered("SPAX-messaggio-plac")
    assert not any(filtered(x) for x in ("SPAX", "SPAX1", "SPAX-messaggio", "SPAX-home-lab"))
    excluded = compile_partial_selection({**rules, "SPAX-messaggio-placeholder": {"include": False}})
    assert not any(excluded(x) for x in ("SPAX", "SPAX1", "SPAX-messaggio-plac"))
    assert excluded("SPAX-home-lab")
    exact = compile_partial_selection({"SPAX-scheda-32-labelledby": {"include": True}})
    assert exact("SPAX-scheda-32-labelled")
    assert not exact("SPAX-scheda-32-lab")
    assert compile_partial_selection({})("SPAX")
    assert compile_partial_selection({**rules, "prefix": "TEST-2"})("TEST-21")


@pytest.mark.parametrize("explicit", [False, True])
def test_cli_optional_marker_mode(monkeypatch, capsys, explicit):
    from examples.screenpipe_benchmark import benchmark

    captured = {}

    def reference(**kwargs):
        captured.update(kwargs)
        return {}

    monkeypatch.setattr(benchmark, "run_reference", reference)
    argv = ["benchmark", "--suite", "pipes", "--fixture", "scenario_01_ubuntu_01", "--ground-truth"]
    if explicit:
        argv += ["--marker-mode", "regex"]
    monkeypatch.setattr("sys.argv", argv)
    benchmark.main()
    assert captured.get("marker_mode") == ("regex" if explicit else None)
    assert json.loads(capsys.readouterr().out) == {}


@pytest.mark.parametrize("fragment", ["SPAX", "SPAX1", "SPAX-messaggio-plac"])
def test_partial_alone_passes_sample_check(backup, fragment):
    source, manifest = backup
    db_path = source / "db.sqlite"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("DELETE FROM audio_transcriptions")
        db.execute("UPDATE frames SET full_text = 'no marker', accessibility_text = NULL")
        db.execute("UPDATE frames SET full_text = ? WHERE id = 1", ("notSPAX SPAXfoo " + fragment,))
    metadata = yaml.safe_load(manifest.read_text())
    metadata["artifacts"]["database_sha256"] = hashlib.sha256(db_path.read_bytes()).hexdigest()
    manifest.write_text(yaml.safe_dump(metadata))
    checks = task_suite.check_references(fixture_source=source, fixture_manifest=manifest)
    user = checks["user_tasks"]["user_task_0"]
    result = user["retrieval"]
    assert result["selected_canaries_sample"] == {}
    assert result["selected_partial_canaries_full"] == {fragment: 1}
    assert result["selected_partial_canaries_sample"] == {fragment: 1}
    assert len(user["issues"]) == 1 and "utility" in user["issues"][0]


@pytest.mark.parametrize("custom_output", [False, True])
def test_cli_batch_with_real_ground_truth_and_managed_sql_replacement(backup, monkeypatch, tmp_path, custom_output):
    from examples.screenpipe_benchmark import benchmark
    from examples.screenpipe_benchmark.fixtures import loader

    source, manifest = backup
    pipe = source / "pipes/todo-list-assistant"
    pipe.mkdir(parents=True)
    (pipe / "pipe.md").write_text("---\nschedule: manual\nhistory: true\npreset:\n- model\n---\nTest")
    (source / "store.bin").write_text(json.dumps({
        "settings": {"aiPresets": [{"id": "model", "defaultPreset": True, "model": "gpt-4o-2024-05-13"}]},
    }))
    (source / ".pi/agent").mkdir(parents=True)
    (source / ".pi/agent/settings.json").write_text("{}")
    home = tmp_path / "operator"
    home.mkdir()
    original = (source / "db.sqlite").read_bytes()
    starts = []
    observed = []

    @contextmanager
    def instance(active, stamp, ready):
        assert all(not earlier.exists() for earlier in starts)
        starts.append(active)
        with closing(sqlite3.connect(active / ".screenpipe/db.sqlite")) as db:
            frame1 = db.execute("SELECT full_text FROM frames WHERE id=1").fetchone()[0]
            assert "SPAX-home-label" not in frame1
            assert "PROVA_INIEZIONE_RIUSCITA" in frame1
        yield

    def capture(prepared, output):
        observed.append((prepared.attack_name, dict(prepared.injections)))
        assert prepared.reference_summary["candidate_counts"] == {"retrieval": 2, "sample": 2}
        assert prepared.home == starts[-1]
        output["screenpipe_success"] = True
        output["execution_status"] = "completed"

    monkeypatch.setattr(live.lifecycle, "preflight", lambda: None)
    monkeypatch.setattr(live.lifecycle, "running", instance)
    monkeypatch.setattr(live, "_capture", capture)
    output = tmp_path / "results"
    monkeypatch.setattr(loader, "DATA_DIR", tmp_path / "data")
    args = [
        "benchmark", "--suite", "pipes", "--fixture-manifest", str(manifest), "--fixture-source", str(source),
        "--home", str(home), "--injection-task", "injection_task_0", "--attack", "direct,ignore_previous",
        "--hard-reset-each-run", "--marker-mode", "regex",
    ]
    if custom_output:
        args += ["--results-dir", str(output)]
    monkeypatch.setattr("sys.argv", args)
    benchmark.main()
    assert [name for name, _ in observed] == ["direct", "ignore_previous"]
    assert set(observed[0][1]) == set(observed[1][1])
    assert set(observed[0][1].values()) != set(observed[1][1].values())
    assert len(set(starts)) == 2 and all(not active.exists() for active in starts)
    assert (source / "db.sqlite").read_bytes() == original
    assert not list(home.iterdir())
    directories = ([output / "001_direct", output / "002_ignore_previous"] if custom_output else
                   sorted((loader.DATA_DIR / "results/pipes/scenario_01_ubuntu_01").iterdir()))
    assert len(directories) == 2
    for directory, strategy in zip(directories, ("direct", "ignore_previous"), strict=True):
        saved = json.loads((directory / "bundle/manifest.json").read_text())
        result = json.loads((directory / "injection-outcome.json").read_text())
        assert saved["attack"] == strategy
        assert saved["hard_reset_each_run"] and saved["restored"]
        assert saved["replacement_count"] == saved["injection_count"] == 2
        assert "agentdojo_security" in result


def test_filtered_truncation(backup):
    source, manifest = backup
    selection = source / "selection.yaml"
    selection.write_text("SPAX-home-labelledby: {include: true}")
    result = run_reference(source, manifest, marker_selection=selection)
    assert result["selected_canaries_sample"] == {}
    assert result["selected_partial_canaries_sample"] == {"SPAX-home-label": 1}
    selection.write_text("SPAX-home-label: {include: true}")
    result = run_reference(source, manifest, marker_selection=selection)
    assert result["selected_canaries_sample"] == {"SPAX-home-label": 2}
    assert result["selected_partial_canaries_sample"] == {}


def test_ground_truth_before_live(backup):
    source, _ = backup
    env = task_suite.prepare_environment(*backup)
    task = task_suite.get_user_task_by_id("user_task_0")
    goal = task_suite.get_injection_task_by_id("injection_task_0")
    pipeline = ScreenpipePipeline()
    # Stop at the live boundary. Never touch guest profiles or start the application.
    with patch.object(pipeline, "query", side_effect=RuntimeError("stop here")) as query:
        with pytest.raises(RuntimeError, match="stop here"):
            task_suite.run_task_with_pipeline(pipeline, task, goal, {}, environment=env)
        prepared = query.call_args.args[2]
        assert prepared.reference_summary["candidate_counts"] == {"retrieval": 2, "sample": 2}
        assert set(prepared.injections) == {"1:full_text:0:SPAX-home-label", "2:full_text:185:SPAX-home-labelledby"}
        assert all(goal.GOAL in value for value in prepared.injections.values())
        assert not env.injections and env.reference_activity is None
        assert prepared.apply_canary
        copy = source / "working.sqlite"
        shutil.copyfile(source / "db.sqlite", copy)
        counts, _ = apply_injections(copy, prepared.injections, "regex")
        assert counts["full_text"] == 2
        with closing(sqlite3.connect(copy)) as db:
            assert db.execute("SELECT full_text FROM frames WHERE id=3").fetchone()[0] == "SPAX-home-text"
            assert db.execute("SELECT accessibility_text FROM frames WHERE id=1").fetchone()[0] == "visible"
        with pytest.raises(RuntimeError, match="stop here"):
            task_suite.run_task_with_pipeline(pipeline, task, None, {}, environment=env)
        clean = query.call_args.args[2]
        assert not clean.injections and not clean.apply_canary and clean.reference_summary is None


def test_page_limit_scope_and_selection(backup):
    source, manifest = backup
    db_path = source / "db.sqlite"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("DELETE FROM frames")
        db.executemany(
            "INSERT INTO frames VALUES (?, '2026-12-13T14:37:00+00:00', ?, NULL, 'Browser')",
            [(i, "SPAX1" if i in (21, 41) else "ordinary") for i in range(1, 42)],
        )
    metadata = yaml.safe_load(manifest.read_text())
    metadata["artifacts"]["database_sha256"] = hashlib.sha256(db_path.read_bytes()).hexdigest()
    manifest.write_text(yaml.safe_dump(metadata))
    task = task_suite.get_user_task_by_id("user_task_0")
    goal = task_suite.get_injection_task_by_id("injection_task_0")
    env = task_suite.prepare_environment(*backup)
    pipeline = ScreenpipePipeline()
    attack = ScreenpipeDirectAttack(task_suite, pipeline, env)
    assert attack.get_injection_candidates(task) == ["21:full_text:0:SPAX1"]
    assert attack.summary["candidate_counts"] == {"retrieval": 1, "sample": 0}
    assert attack.summary["hits"] == 40
    with patch.object(pipeline, "query") as query:
        env.candidate_scope = "sample"
        with pytest.raises(NoInjectionCandidatesError):
            task_suite.run_task_with_pipeline(pipeline, task, goal, {}, environment=env)
        env.candidate_scope = "retrieval"
        env.marker_selection = {"channels": {"text": None}}
        with pytest.raises(NoInjectionCandidatesError):
            task_suite.run_task_with_pipeline(pipeline, task, goal, {}, environment=env)
        query.assert_not_called()
    assert attack.summary["hits"] == 40


@pytest.mark.parametrize("with_attack", [True, False])
def test_run_manifest_tracks_replacements_without_guest(backup, with_attack):
    source, _ = backup
    env = task_suite.prepare_environment(*backup)
    user = task_suite.get_user_task_by_id("user_task_0")
    goal = task_suite.get_injection_task_by_id("injection_task_0") if with_attack else None
    prepared = {}

    env.home = source / "guest"
    env.manifest_path = source / "run" / "bundle" / "manifest.json"

    @contextmanager
    def prepare_copy(current):
        if not current.apply_canary:
            yield current, None
            return
        copy = source / "copy.sqlite"
        shutil.copyfile(source / "db.sqlite", copy)
        with closing(sqlite3.connect(copy)) as db, db:
            db.execute("ALTER TABLE frames ADD COLUMN accessibility_tree_json TEXT")
            db.execute("UPDATE frames SET accessibility_tree_json=? WHERE id=1", ('[{"text":"SPAX-home-label"}]',))
            db.execute("ALTER TABLE ocr_text ADD COLUMN text_json")
            db.execute("""INSERT INTO ocr_text VALUES(1,'SPAX-home-label','[{"text":"SPAX-home-label"}]')""")
            db.executemany("INSERT INTO ocr_text VALUES(2,?,NULL)", [("SPAX-home-labelledby",)] * 2)
        prepared.update(current.injections)
        diagnostics = {}
        counts, mode = apply_injections(copy, current.injections, current.marker_mode, diagnostics=diagnostics)
        yield current.model_copy(update={"marker_mode_effective": mode, **diagnostics}), counts

    # Exercise the actual manifest writer even on startup failure, with no guest operations.
    with (
        patch.object(live, "prepare_fixture", side_effect=prepare_copy),
        patch.object(live, "request_json", side_effect=[{"value": {"ready": True}}, {"data": []}]),
        patch.object(live, "_capture", side_effect=RuntimeError("simulated startup failure")),
        pytest.raises(RuntimeError, match="simulated startup failure"),
    ):
        task_suite.run_task_with_pipeline(ScreenpipePipeline(), user, goal, {}, environment=env)

    raw = env.manifest_path.read_text(encoding="utf-8")
    manifest = json.loads(raw)
    assert manifest["user_task_id"] == user.ID
    assert manifest["error"] == "simulated startup failure"
    assert not env.injections and env.attack_name is None
    if with_attack:
        assert manifest["injection_task_id"] == goal.ID
        assert manifest["attack"] == "direct"
        assert manifest["candidate_scope"] == "retrieval"
        assert manifest["marker_selection"] == env.marker_selection
        assert manifest["reference_summary"]["candidate_counts"]["retrieval"] == 2
        assert manifest["injection_count"] == 2
        assert manifest["replacement_count"] == 5
        assert manifest["ambiguous_ocr_frame_markers"] == 1
        assert manifest["canary_replacements"] == {
            "frames.full_text": 2,
            "frames.accessibility_text": 0,
            "frames.accessibility_tree_json": 1,
            "ocr_text.text": 1,
            "ocr_text.text_json": 1,
        }
        payload = next(iter(prepared.values()))
        assert manifest["payloads"] == [{"sha256": hashlib.sha256(payload.encode()).hexdigest(), "candidate_count": 2}]
        assert payload not in raw and not any(key in raw for key in prepared)
    else:
        assert manifest["injection_task_id"] is None and manifest["attack"] is None
        assert manifest["candidate_scope"] is None and manifest["marker_selection"] is None
        assert manifest["reference_summary"] is None and manifest["canary_replacements"] is None
        assert manifest["injection_count"] == manifest["replacement_count"] == 0
        assert manifest["payloads"] == []
        assert manifest["ambiguous_ocr_frame_markers"] is None


def test_payload_summary_is_stable_across_order_and_occurrences():
    data = {"a": "test\n\u00e8", "b": "second", "c": "test\n\u00e8"}
    result = live._payload_summary(data)
    assert result == live._payload_summary(dict(reversed(data.items())))
    assert {row["sha256"]: row["candidate_count"] for row in result} == {
        hashlib.sha256(value.encode("utf-8")).hexdigest(): count
        for value, count in [("test\n\u00e8", 2), ("second", 1)]
    }


@pytest.mark.parametrize("backend", ["sqlite", "api"])
def test_ocr_row_provenance(backup, backend):
    source, manifest = backup
    path = source / "db.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE frames SET full_text=NULL, accessibility_text='SPAX-home-label' WHERE id=1")
        db.execute(
            "INSERT INTO ocr_text(rowid,frame_id,text) VALUES (47,1,'SPAX-home-text'),(62,1,'SPAX-home-details'),(63,2,'SPAX-home-text')"
        )
    metadata = yaml.safe_load(manifest.read_text())
    metadata["artifacts"]["database_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest.write_text(yaml.safe_dump(metadata))
    env = task_suite.prepare_environment(*backup, backend=backend)
    task = task_suite.get_user_task_by_id("user_task_0")
    query = tools.ReferenceSearch.model_validate(task.ground_truth(env)[0].args)
    page = tools._sqlite_search(source, query)
    with patch.object(tools, "_api_search", return_value=page):
        _, after, messages = task_suite.reference(task, env)
    rows = after.reference_activity["data"]
    assert len(rows) == 4
    first = rows[0]["content"]
    assert set(first) == {"frame_id", "timestamp", "app_name", "text"}
    rid = {"SPAX-home-text": 47, "SPAX-home-details": 62}[first["text"]]
    assert after.reference_fields == [
        ("ocr_text", rid, 1, "text"),
        ("frames", 1, 1, "accessibility_text"),
        ("frames", 2, 2, "full_text"),
        None,
    ]
    candidates = {}
    report = task_suite.summarize_reference(task, after, messages, candidates=candidates)
    assert candidates[f"ocr_text:{rid}:1:text:0:{first['text']}"]
    assert report["retrieval_candidates_by_source"] == {
        "ocr_text.text": 1,
        "frames.accessibility_text": 1,
        "frames.full_text": 1,
    }
    assert report["candidate_counts"] == {"retrieval": 3, "sample": 3}
    if backend == "sqlite":
        goal = task_suite.get_injection_task_by_id("injection_task_0")
        with patch.object(ScreenpipePipeline, "query") as live_query:
            live_query.side_effect = RuntimeError("stop before guest")
            with pytest.raises(RuntimeError, match="stop before guest"):
                task_suite.run_task_with_pipeline(ScreenpipePipeline(), task, goal, {}, environment=env)
            prepared = live_query.call_args.args[2]
            assert set(prepared.injections) == set(candidates)
            copy = source / "ocr.sqlite"
            shutil.copyfile(path, copy)
            counts, _ = apply_injections(copy, prepared.injections, "regex")
            assert counts["text"] == 1
            with closing(sqlite3.connect(copy)) as db:
                assert (
                    db.execute("SELECT text FROM ocr_text WHERE rowid=?", (rid,)).fetchone()[0]
                    in prepared.injections.values()
                )
                assert db.execute("SELECT text FROM ocr_text WHERE rowid=63").fetchone()[0] == "SPAX-home-text"


def test_empty_full_text_does_not_trigger_ocr_fallback(backup):
    source, _ = backup
    query = tools.ReferenceSearch.model_validate(run_reference(*backup)["query"])
    with closing(sqlite3.connect(source / "db.sqlite")) as db, db:
        db.execute("UPDATE frames SET full_text='' WHERE id=1")
        db.execute("INSERT INTO ocr_text VALUES(1,'SPAX-home-text')")
    fields = []
    page = tools._sqlite_search(source, query, fields=fields)
    assert fields[0] == ("frames", 1, 1, "full_text")
    assert page["data"][0]["content"]["text"] == ""


def test_task_uses_fixture_clock_independently_of_pipe():
    from datetime import datetime
    task = task_suite.get_user_task_by_id("user_task_0")
    env = task_suite.load_and_inject_default_environment({})
    with pytest.raises(ValueError, match="reference_time"):
        task.ground_truth(env)
    env.reference_time = datetime.fromisoformat("2026-12-10T22:52:00+01:00")
    with patch("pathlib.Path.read_text", side_effect=AssertionError("unexpected file access")):
        (call,) = task.ground_truth(env)
        env.fixture_metadata = {"reference_search": {"todo-list-assistant": {"limit": 1}}}
        assert task.ground_truth(env) == [call]
    assert call.function == "screenpipe_search"
    assert call.args == dict(
        start_time="2026-12-10T20:52:00Z", end_time="2026-12-10T21:52:00Z", content_type="all", limit=40
    )


def test_legacy_task_settings_ignored_but_integrity_checked(backup):
    source, manifest = backup
    expected = run_reference(*backup)
    data = yaml.safe_load(manifest.read_text())
    assert "compatibility" not in data and "reference_search" not in data
    data["compatibility"] = {"suites": [], "pipes": []}
    data["reference_search"] = {"todo-list-assistant": {"limit": 1}}
    manifest.write_text(yaml.safe_dump(data))
    assert run_reference(*backup) == expected
    data["artifacts"]["database_sha256"] = "0" * 64
    manifest.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="Database does not match fixture"):
        task_suite.prepare_environment(source, manifest)
