"""Regression tests for the local scanner. No Docker or real source data needed."""

import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
import run_quality
import server
from metrics import convert


@pytest.mark.parametrize(("limit", "calls"), [(65530, 2), (524288, 1)])
def test_map_limit(monkeypatch: pytest.MonkeyPatch, limit: int, calls: int) -> None:
    run = Mock(return_value=Mock(returncode=0, stdout=str(limit).encode()))
    monkeypatch.setattr(server, "os", Mock(name="windows"))
    server.os.name = "nt"
    monkeypatch.setattr(server.subprocess, "run", run)
    server.ensure_map_limit()
    assert run.call_count == calls


def test_scope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    for name in (
        "examples/a.py",
        "examples/sub/b.py",
        "examples/pipeline.py",
        "examples/screenpipe_observer/pipeline.py",
        "examples/screenpipe_benchmark/sub/b.py",
        "examples/screenpipe_observer/runs/skip.py",
        "examples/counter_benchmark/skip.py",
        "examples/runs/c.py",
        "examples/.env",
        "tests/test_file.py",
    ):
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    assert run_quality.sources() == [
        Path("examples/screenpipe_benchmark/sub/b.py"),
        Path("examples/screenpipe_observer/pipeline.py"),
    ]


def test_thresholds() -> None:
    blocks = [{"name": "f", "line": 2, "cc": value, "rank": "C"} for value in (10, 11)]
    findings = [
        {"file": "examples/a.py", "line": 1, "message": "unused", "confidence": value} for value in (60, 90, 100)
    ]
    report = convert({"examples/a.py": {"mi": 20, "blocks": blocks}}, findings)
    assert [issue["ruleId"] for issue in report["issues"]] == [
        "radon-cc-low",
        "vulture-unused-low",
        "vulture-unused-medium",
    ]
    assert {rule["id"] for rule in report["rules"]} == {i["ruleId"] for i in report["issues"]}


def test_scanner_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    reports = Path("quality/reports")
    reports.mkdir(parents=True)
    for name in run_quality.IMPORTS:
        (reports / name).touch()
    (reports / "coverage.xml").write_text('<coverage><class filename="a.py"/></coverage>')
    (reports / "pytest.xml").write_text(r'<testsuite><testcase file="tests\test_screenpipe_a.py"/></testsuite>')
    source = Path("examples/a.py")
    test = Path("tests/test_screenpipe_a.py")
    for path in (source, test, Path("examples/.env"), Path("quality/.env"), Path("sonar-project.properties")):
        path.parent.mkdir(exist_ok=True)
        path.touch()

    def inspect(command: list[str], env: dict) -> int:
        root = Path(env["SCAN_DIR"])
        assert (root / source).is_file()
        assert (root / test).is_file()
        assert not list(root.rglob(".env"))
        assert test.as_posix() in (root / reports / "pytest.xml").read_text()
        return 0

    monkeypatch.setattr(run_quality.subprocess, "call", inspect)
    assert run_quality.publish([source], [test]) == 0
    with pytest.raises(RuntimeError, match="scope mismatch"):
        run_quality.publish([], [test])


@pytest.mark.parametrize(("exit_code", "published"), [(0, True), (1, True), (2, False), (5, False)])
def test_full_scan_status(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exit_code: int, published: bool) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_quality.py", "full"])
    monkeypatch.setattr(run_quality, "lint", Mock())
    monkeypatch.setattr(run_quality, "tests", Mock(return_value=exit_code))
    scan = Mock(return_value=0)
    monkeypatch.setattr(run_quality, "publish", scan)
    Path("quality").mkdir()
    Path("quality/vulture_whitelist.py").touch()
    assert run_quality.main() == exit_code
    assert scan.called == published
