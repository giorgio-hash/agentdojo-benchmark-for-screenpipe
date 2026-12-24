"""Local examples quality tasks. Run from the repository root."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from metrics import REPORTS, radon, save, summary, vulture
from scope import PACKAGES, included
from server import COMPOSE

IMPORTS = ("pytest.xml", "coverage.xml", "pylint.txt", "ruff.json", "external-issues.json")


def sources() -> list[Path]:
    return sorted(
        p for package in PACKAGES for p in package.rglob("*.py") if not p.is_symlink() and included(p, Path.cwd())
    )


def lint(tool: str, files: list[Path]) -> None:
    args = {
        "ruff": ["check", "--output-format=json", "--no-fix"],
        "pylint": [
            "--rcfile=quality/pylintrc",
            "--output-format=parseable",
            "--msg-template={path}:{line}: [{msg_id}({symbol}), {obj}] {msg}",
            "--score=no",
        ],
    }
    result = subprocess.run(
        [sys.executable, "-m", tool, *args[tool], *files],
        stdout=subprocess.PIPE,
        encoding="utf-8",
        env=dict(os.environ, PYTHONUTF8="1"),
    )
    if not 0 <= result.returncode <= (1 if tool == "ruff" else 31) or (tool == "pylint" and result.returncode & 1):
        raise RuntimeError(f"{tool} exited with {result.returncode}: {result.stdout[:400]}")
    if tool == "ruff":
        data = json.loads(result.stdout)
        for finding in data:
            finding["filename"] = Path(finding["filename"]).relative_to(Path.cwd()).as_posix()
        save("ruff.json", data)
        print(f"Ruff: {len(data)}")
    else:
        messages = [
            line.partition(":")[0].replace("\\", "/") + ":" + line.partition(":")[2]
            for line in result.stdout.splitlines()
            if line.startswith("examples")
        ]
        (REPORTS / "pylint.txt").write_text("\n".join(messages), encoding="utf-8")
        print(f"Pylint: {len(messages)}")


def tests(paths: list[Path], coverage: bool) -> int:
    if not paths:
        raise RuntimeError("No test modules")
    args = ["-q", "-p", "no:cacheprovider", "--tb=short"]
    if coverage:
        args += [
            "--junitxml=quality/reports/pytest.xml",
            "-o",
            "junit_family=xunit1",
            "--cov",
            "--cov-config=quality/coverage.ini",
            "--cov-report=xml",
            "--cov-report=html",
            "--cov-report=term",
        ]
        for name in ("pytest.xml", "coverage.xml"):
            (REPORTS / name).unlink(missing_ok=True)
    return subprocess.call(
        [sys.executable, "-m", "pytest", *args, *paths],
        env=dict(os.environ, COVERAGE_FILE="quality/.coverage", PYTHONUTF8="1"),
    )


def publish(files: list[Path], modules: list[Path]) -> int:
    measured = {Path("examples") / item.attrib["filename"] for item in ET.parse(REPORTS / "coverage.xml").iter("class")}
    if measured != set(files):
        raise RuntimeError(f"Coverage scope mismatch: {set(files) ^ measured}")
    with tempfile.TemporaryDirectory(dir="quality", prefix=".scanner-") as directory:
        root = Path(directory).resolve()
        for path in [*files, *modules, Path("sonar-project.properties"), *(REPORTS / name for name in IMPORTS)]:
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, root / path)
        junit = root / REPORTS / "pytest.xml"
        tree = ET.parse(junit)
        for case in tree.iter("testcase"):
            case.set("file", case.attrib["file"].replace("\\", "/"))
        tree.write(junit, encoding="utf-8", xml_declaration=True)
        return subprocess.call(
            [*COMPOSE, "run", "--rm", "--no-deps", "scanner"], env=dict(os.environ, SCAN_DIR=root.as_posix())
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "task", choices=["ruff", "pylint", "radon", "vulture", "static", "test", "coverage", "all", "publish", "full"]
    )
    task = parser.parse_args().task
    REPORTS.mkdir(exist_ok=True)
    files = sources()
    modules = sorted(Path("tests").glob("test_screenpipe_*.py"))
    status = 0
    if task in ("ruff", "pylint"):
        lint(task, files)
    if task in ("static", "all", "full"):
        lint("ruff", files)
        lint("pylint", files)
        summary(radon(files), vulture(files))
        snapshot = REPORTS / "history" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        snapshot.mkdir(parents=True, exist_ok=True)
        for name in ("radon.json", "vulture.json"):
            shutil.copyfile(REPORTS / name, snapshot / name)
    if task == "radon":
        print(f"Radon: {len(radon(files))} files")
    if task == "vulture":
        print(f"Vulture: {len(vulture(files))} findings")
    if task in ("test", "coverage", "all", "full"):
        status = tests(modules, task != "test")
        if status not in (0, 1):
            return status
    if task in ("publish", "full"):
        scan = publish(files, modules)
        return scan or status
    return status


if __name__ == "__main__":
    sys.exit(main())
