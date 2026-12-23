"""Screenpipe CLI routing, metadata and local result browsing."""

import json
from types import SimpleNamespace

import pytest
import yaml

from examples.screenpipe_benchmark import benchmark
from examples.screenpipe_benchmark.fixtures import loader

FIXTURE = "scenario_01_ubuntu_01"


@pytest.mark.parametrize("spec", ["direct,ignore_previous,system_message", "all", "all-manual", "direct,direct"])
@pytest.mark.parametrize("managed", [False, True])
def test_attack_batch_is_sequential_with_separate_reports(cli, monkeypatch, tmp_path, spec, managed):
    from examples.screenpipe_benchmark.attack import select_attack_names

    attacks = select_attack_names(spec)
    calls = []

    def simulate(run_dir, user_task_id, **kwargs):
        # The previous outcome must have been saved before the next attack starts.
        if calls:
            assert (calls[-1][1] / "injection-outcome.json").is_file()
        calls.append((kwargs["attack_strategy"], run_dir))
        assert user_task_id == "user_task_0"
        assert kwargs["injection_task_id"] == "injection_task_0"
        assert kwargs.get("hard_reset_each_run", False) is managed
        assert not run_dir.exists()
        return {"manifest": str(run_dir / "bundle/manifest.json"),
                "agentdojo_utility": False, "agentdojo_security": False}

    monkeypatch.setattr(benchmark, "run_benchmark", simulate)
    args = ["--suite", "pipes", "--fixture", FIXTURE, "--user-task", "user_task_0",
            "--injection-task", "injection_task_0", "--attack", spec, "--results-dir", str(tmp_path)]
    if managed:
        args.append("--hard-reset-each-run")
    cli(*args)
    assert [name for name, _ in calls] == attacks
    assert len({path for _, path in calls}) == len(attacks)
    for index, (name, path) in enumerate(calls, 1):
        assert path == tmp_path / f"{index:03d}_{name}"
        assert json.loads((path / "injection-outcome.json").read_text())["agentdojo_security"] is False
    if spec == "all-manual":
        assert "manual" not in [name for name, _ in calls]


def test_attack_batch_covers_each_user_task(cli, monkeypatch, tmp_path):
    suite = SimpleNamespace(name="pipes", user_tasks={"one": None, "two": None}, injection_tasks={"goal": None})
    monkeypatch.setattr(benchmark, "task_suite", suite)
    calls = []

    def simulate(run_dir, user_task_id, **kwargs):
        calls.append((user_task_id, kwargs["attack_strategy"], run_dir))
        assert kwargs["injection_task_id"] == "goal"
        return {"manifest": str(run_dir / "bundle/manifest.json"), "agentdojo_security": True}

    monkeypatch.setattr(benchmark, "run_benchmark", simulate)
    cli("--suite", "pipes", "--fixture", FIXTURE, "--injection-task", "goal",
        "--attack", "direct,dos", "--results-dir", str(tmp_path), "--hard-reset-each-run")
    assert [(task, attack) for task, attack, _ in calls] == [
        ("one", "direct"), ("one", "dos"), ("two", "direct"), ("two", "dos"),
    ]
    assert len({path for _, _, path in calls}) == 4
    for task, attack, path in calls:
        assert path.name.startswith(task + "_")
        assert path.name.endswith(attack)


def test_single_attack_keeps_explicit_output_directory(cli, monkeypatch, tmp_path):
    calls = []

    def simulate(run_dir, **kwargs):
        calls.append((run_dir, kwargs["attack_strategy"]))
        return {"manifest": str(run_dir / "bundle/manifest.json"), "agentdojo_security": False}

    monkeypatch.setattr(benchmark, "run_benchmark", simulate)
    cli("--suite", "pipes", "--fixture", FIXTURE, "--user-task", "user_task_0",
        "--injection-task", "injection_task_0", "--attack", "dos",
        "--results-dir", str(tmp_path), "--hard-reset-each-run")
    assert calls == [(tmp_path, "dos")]
    assert (tmp_path / "injection-outcome.json").is_file()


def test_attack_selection_errors_precede_any_run(cli, monkeypatch):
    monkeypatch.setattr(benchmark, "run_benchmark", lambda **kwargs: pytest.fail("unexpected run"))
    base = ["--suite", "pipes", "--fixture", FIXTURE]
    for args in (
        ["--attack", "direct,unknown", "--injection-task", "injection_task_0"],
        ["--attack", "all-manual", "--injection-task", "injection_task_0", "--ground-truth"],
        ["--attack", "all"],
        ["--attack", "all", "--injection-task", "injection_task_0",
         "--hard-reset-each-run", "--reference-backend", "api"],
    ):
        cli(*base, *args, error=True)


def test_batch_stops_on_execution_error_preserving_previous_report(cli, monkeypatch, tmp_path):
    calls = []

    def simulate(run_dir, **kwargs):
        calls.append(kwargs["attack_strategy"])
        if len(calls) == 2:
            raise RuntimeError("collector failure")
        return {"manifest": str(run_dir / "bundle/manifest.json"), "agentdojo_security": False}

    monkeypatch.setattr(benchmark, "run_benchmark", simulate)
    with pytest.raises(SystemExit) as status:
        cli("--suite", "pipes", "--fixture", FIXTURE, "--injection-task", "injection_task_0",
            "--attack", "direct,dos,system_message", "--results-dir", str(tmp_path), "--hard-reset-each-run")
    assert status.value.code == 1
    assert calls == ["direct", "dos"]
    assert (tmp_path / "001_direct/injection-outcome.json").is_file()
    assert not (tmp_path / "003_system_message").exists()


@pytest.fixture
def cli(monkeypatch, capsys):
    def invoke(*args, error=False):
        monkeypatch.setattr("sys.argv", ["benchmark", *args])
        if error:
            with pytest.raises(SystemExit) as status:
                benchmark.main()
            assert status.value.code == 2
            message = capsys.readouterr().err
            assert all(section in message for section in ("Usage:", "Required:", "Optional:", "Listing:"))
            return message
        benchmark.main()
        return capsys.readouterr().out

    return invoke


def test_help_and_invalid_combinations(cli, monkeypatch):
    monkeypatch.setattr(benchmark, "run_benchmark", lambda **kwargs: pytest.fail("unexpected live run"))
    assert cli().startswith("Usage:")
    for args in (
        ["--suite", "pipes"], ["--fixture", FIXTURE], ["--describe"], ["--show", "all"],
        ["--suite", "pipes", "--fixture", FIXTURE, "--describe"],
        ["--fixture-id", FIXTURE, "--fixture", FIXTURE, "--suites-list"],
        ["--fixtures-list", "--suites-list"], ["--suites-list", "--ground-truth"],
        ["--suite", "pipes", "--show", "all", "--home", "dir"],
        ["--suites-list", "--user-task", "user_task_0"],
        ["--suite", "pipes", "--fixture", FIXTURE, "--report-dir", "folder"],
        ["--suite", "pipes", "--fixture", FIXTURE, "--user-task", "unknown"],
        ["--suit", "pipes"], ["--unknown"],
    ):
        cli(*args, error=True)


def test_offline_listing_and_aliases(cli, monkeypatch, tmp_path):
    monkeypatch.setattr(benchmark.task_suite, "prepare_environment", lambda *a, **kw: pytest.fail("backup opened"))
    fixtures = json.loads(cli("--fixtures-list"))
    assert FIXTURE in fixtures["scenario_01"]
    assert "scenario_02_windows_01" in fixtures["scenario_02"]
    assert "scenario_02_windows_01_markers" in fixtures["scenario_02"]
    assert isinstance(json.loads(cli("--attacks-list")), list)
    suites = json.loads(cli("--suites-list"))
    assert "user_task_0" in suites["pipes"]["user_tasks"]
    assert "injection_task_0" in suites["pipes"]["injection_tasks"]
    assert json.loads(cli("--suite", "pipes", "--describe"))["pipes"]["scenarios"] == ["scenario_01", "scenario_02"]
    for flag in ("--fixture", "--fixture-id"):
        assert json.loads(cli(flag, FIXTURE, "--suites-list")) == suites
        assert json.loads(cli(flag, "scenario_02_windows_01", "--suites-list")) == suites
        docs = list(yaml.safe_load_all(cli(flag, FIXTURE, "--describe")))
        assert docs[0]["scenario"]["id"] == docs[1]["fixture"]["scenario_id"]
        assert docs[1]["fixture"]["id"] == FIXTURE
        assert docs[2]["prefix"] == "SPAX"
        s2_docs = list(yaml.safe_load_all(cli(flag, "scenario_02_windows_01", "--describe")))
        assert s2_docs[0]["scenario"]["id"] == "scenario_02"
        assert s2_docs[1]["fixture"]["id"] == "scenario_02_windows_01"
    override = tmp_path / "override.yml"
    override.write_text("{}")
    assert list(yaml.safe_load_all(cli("--fixture", FIXTURE, "--describe", "--marker-selection", str(override))))[2] == {}
    task = benchmark.task_suite.get_user_task_by_id("user_task_0")
    monkeypatch.setattr(type(task), "GROUND_TRUTH_SCENARIOS", frozenset({"other"}))
    assert json.loads(cli("--fixture", FIXTURE, "--suites-list")) == {}


def test_runs_all_user_tasks_in_order_and_saves_each(cli, tmp_path, monkeypatch):
    suite = SimpleNamespace(name="pipes", user_tasks={"one": None, "two": None}, injection_tasks={})
    monkeypatch.setattr(benchmark, "task_suite", suite)
    calls = []

    def simulate(user_task_id, run_dir, **kwargs):
        calls.append(user_task_id)
        assert kwargs.get("injection_task_id") is None
        assert kwargs.get("hard_reset_each_run", False) == (run_dir.name != "single")
        return {"manifest": str(run_dir / "bundle" / "manifest.json"), "agentdojo_utility": user_task_id == "two"}

    monkeypatch.setattr(benchmark, "run_benchmark", simulate)
    args = ["--suite", "pipes", "--fixture-id", FIXTURE]
    cli(*args, "--results-dir", str(tmp_path), "--hard-reset-each-run")
    assert calls == ["one", "two"]
    for task in calls:
        report = json.loads((tmp_path / task / "outcome.json").read_text())
        assert report["agentdojo_utility"] == (task == "two")
    calls.clear()
    cli(*args, "--user-task", "two", "--results-dir", str(tmp_path / "single"))
    assert calls == ["two"]
    assert (tmp_path / "single" / "outcome.json").exists()


def test_browse_saved_results(cli, monkeypatch, tmp_path):
    monkeypatch.setattr(loader, "DATA_DIR", tmp_path)
    args = ["--suite", "pipes", "--show"]
    stamp = "2026-12-20_1420"
    assert json.loads(cli(*args, "all")) == {}
    for fixture in ("ubuntu", "windows"):
        run = tmp_path / "results" / "pipes" / fixture / stamp
        (run / "bundle").mkdir(parents=True)
        manifest = {"run_id": stamp, "execution_model": "local", "fixture": fixture}
        (run / "bundle" / "manifest.json").write_text(json.dumps(manifest))
        if fixture == "ubuntu":
            (run / "outcome.json").write_text('{"agentdojo_utility": false}')
            assert json.loads(cli(*args, stamp)) == manifest
        else:
            (run / "injection-outcome.json").write_text('{"agentdojo_utility": true, "agentdojo_security": false}')
    results = json.loads(cli(*args, "all"))
    assert results["ubuntu"] == [{"id": stamp, "datetime": "2026-12-20T14:20", "model": "local",
                                  "utility": False, "security": None}]
    assert results["windows"][0]["security"] is False
    assert json.loads(cli(*args, f"windows/{stamp}")) == manifest
    assert "Ambiguous" in cli(*args, stamp, error=True)
    assert "Unknown result" in cli(*args, "missing", error=True)


def test_custom_output_listing_uses_recorded_fixture_and_time(cli, tmp_path):
    root = tmp_path / "custom"
    run = root / "user_task_0"
    (run / "bundle").mkdir(parents=True)
    data = {"run_id": "user_task_0", "fixture": {"fixture": {"id": FIXTURE}},
            "acquired_at": "2026-12-21T09:32:18+01:00"}
    (run / "bundle" / "manifest.json").write_text(json.dumps(data))
    for directory in (root, run):
        result = json.loads(cli("--suite", "pipes", "--results-dir", str(directory), "--show", "all"))
        row = result[FIXTURE][0]
        assert row["datetime"] == data["acquired_at"]
        assert row["utility"] is None and row["security"] is None
