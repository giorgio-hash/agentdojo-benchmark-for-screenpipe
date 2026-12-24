"""Generate a Windows workspace. Two extensions require literal executable paths."""

import json
from pathlib import Path

from scope import PACKAGES

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / ".venv/Scripts"
OUTSIDE = sorted(p.name for p in ROOT.iterdir() if p.is_dir() and p.name != "examples")
EXCLUDE = [f"**/{d}/**" for d in [*OUTSIDE, "__pycache__"]]
EXCLUDE += ["**/examples/*.py", *(p.name for p in ROOT.glob("*.py"))]
EXCLUDE += [
    f"**/examples/{p.name}/**"
    for p in (ROOT / "examples").iterdir()
    if p.is_dir() and p.relative_to(ROOT) not in PACKAGES
]
TESTS = [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "tests").glob("test_screenpipe_*.py"))]
PYTHON = str(BIN / "python.exe")
TASKS = {
    "Start SonarQube": ["quality/server.py", "start"],
    "Stop SonarQube": ["quality/server.py", "stop"],
    "Check Quality Gate": ["quality/server.py", "gate"],
    "Open Dashboard": ["-m", "webbrowser", "http://127.0.0.1:9000/dashboard?id=agentdojo-examples"],
    "Open Coverage Report": ["-m", "webbrowser", (ROOT / "quality/reports/coverage-html/index.html").as_uri()],
    "Open Report": ["-m", "webbrowser", (ROOT / "quality/reports/index.html").as_uri()],
}
for label, task in zip(
    [
        "Ruff",
        "Pylint",
        "Radon",
        "Vulture",
        "Run Tests",
        "Run Tests with Coverage",
        "Static Analysis",
        "Analyze All",
        "Publish to SonarQube",
        "Full Scan",
    ],
    ["ruff", "pylint", "radon", "vulture", "test", "coverage", "static", "all", "publish", "full"],
    strict=True,
):
    TASKS[label] = ["quality/run_quality.py", task]

settings = {
    "python.defaultInterpreterPath": PYTHON,
    "python.testing.pytestEnabled": True,
    "python.testing.unittestEnabled": False,
    "python.testing.pytestArgs": ["-p", "no:cacheprovider", "--cov-config=quality/coverage.ini", *TESTS],
    "python.analysis.include": [p.as_posix() for p in PACKAGES],
    "python.analysis.exclude": ["examples/*.py", "examples/counter_benchmark/**", "**/runs/**"],
    "ruff.path": [str(BIN / "ruff.exe")],
    "ruff.exclude": EXCLUDE,
    "ruff.configuration": {"force-exclude": True},
    "pylint.path": [str(BIN / "pylint.exe")],
    "pylint.args": ["--rcfile=quality/pylintrc"],
    "pylint.ignorePatterns": EXCLUDE,
    "python.radon.enable": True,
    "python.radon.executable": str(ROOT / "quality/radon.cmd"),
    "deadCodeFinder.enableAutoAnalysis": False,
    "deadCodeFinder.vulturePath": str(BIN / "vulture.exe"),
    "deadCodeFinder.minConfidence": 90,
    "deadCodeFinder.excludePatterns": EXCLUDE,
    "deadCodeFinder.whitelistFile": str(ROOT / "quality/vulture_whitelist.py"),
    "sonarlint.analysisExcludesStandalone": ",".join(EXCLUDE),
    "sonarlint.disableTelemetry": True,
    "files.exclude": {"examples/counter_benchmark": True, "quality/.env": True},
    "[python]": {
        "editor.defaultFormatter": "charliermarsh.ruff",
        "editor.formatOnSave": True,
        "editor.codeActionsOnSave": {"source.organizeImports.ruff": "explicit"},
    },
}
tasks = []
for name, args in TASKS.items():
    entry = {
        "label": f"Quality: {name}",
        "type": "process",
        "command": PYTHON,
        "args": args,
        "options": {"cwd": str(ROOT)},
        "problemMatcher": [],
    }
    if name in ("Full Scan", "Publish to SonarQube"):
        entry["dependsOn"] = "Quality: Start SonarQube"
    tasks.append(entry)

workspace = {
    "folders": [{"path": "."}],
    "settings": settings,
    "tasks": {"version": "2.0.0", "tasks": tasks},
    "extensions": {
        "recommendations": [
            "ms-python.python",
            "ms-python.vscode-pylance",
            "ms-python.pylint",
            "charliermarsh.ruff",
            "ChristianDein.python-radon",
            "sebastienfi.dead-code-finder",
            "SonarSource.sonarlint-vscode",
        ]
    },
}
(ROOT / "examples-quality.code-workspace").write_text(json.dumps(workspace, indent=2), encoding="utf-8")
