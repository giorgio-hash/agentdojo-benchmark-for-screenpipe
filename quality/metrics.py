"""Compute source metrics and convert high-confidence findings to Sonar issues."""

import json
from html import escape
from pathlib import Path

from radon.complexity import cc_rank, cc_visit, sorted_results
from radon.metrics import h_visit, mi_rank, mi_visit
from vulture import Vulture

REPORTS = Path("quality/reports")


def save(name: str, data: object) -> None:
    (REPORTS / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def radon(files: list[Path]) -> dict:
    metrics = {}
    for file in files:
        code = file.read_text(encoding="utf-8-sig")
        mi = mi_visit(code, multi=True)
        blocks = sorted_results(cc_visit(code))
        metrics[file.as_posix()] = {
            "mi": mi,
            "rank": mi_rank(mi),
            "halstead": h_visit(code).total._asdict(),
            "blocks": [
                {"name": b.fullname, "line": b.lineno, "cc": b.complexity, "rank": cc_rank(b.complexity)}
                for b in blocks
            ],
        }
    save("radon.json", metrics)
    return metrics


def vulture(files: list[Path]) -> list[dict]:
    analyzer = Vulture()
    analyzer.scavenge([str(p) for p in [*files, Path("quality/vulture_whitelist.py")]])
    if analyzer.exit_code:
        raise RuntimeError("Vulture could not read all files")
    findings = [
        {
            "file": Path(item.filename).resolve().relative_to(Path.cwd()).as_posix(),
            "line": item.first_lineno,
            "message": item.message,
            "confidence": item.confidence,
        }
        for item in analyzer.get_unused_code(min_confidence=60)
    ]
    save("vulture.json", findings)
    return findings


def convert(metrics: dict, findings: list[dict]) -> dict:
    rules, issues = {}, []

    def issue(engine: str, kind: str, title: str, message: str, path: str, line: int, level: str) -> None:
        key = f"{engine}-{kind}-{level.lower()}"
        rules[key] = {
            "id": key,
            "engineId": engine,
            "name": title,
            "description": title,
            "type": "CODE_SMELL",
            "cleanCodeAttribute": "FOCUSED",
            "severity": {"HIGH": "CRITICAL", "MEDIUM": "MAJOR", "LOW": "MINOR"}[level],
            "impacts": [{"softwareQuality": "MAINTAINABILITY", "severity": level}],
        }
        issues.append(
            {"ruleId": key, "primaryLocation": {"message": message, "filePath": path, "textRange": {"startLine": line}}}
        )

    for path, data in metrics.items():
        for block in data["blocks"]:
            cc = block["cc"]
            if cc > 10:
                issue(
                    "radon",
                    "cc",
                    "Reduce cyclomatic complexity",
                    f"{block['name']} has complexity {cc} ({block['rank']}, target <= 10)",
                    path,
                    block["line"],
                    "HIGH" if cc > 30 else "MEDIUM" if cc > 20 else "LOW",
                )
        if data["mi"] < 20:
            issue(
                "radon",
                "mi",
                "Improve maintainability",
                f"MI {data['mi']:.2f} (target >= 20)",
                path,
                1,
                "HIGH" if data["mi"] < 10 else "MEDIUM",
            )
    for item in findings:
        if item["confidence"] >= 90:
            issue(
                "vulture",
                "unused",
                "Review potentially unused code",
                f"{item['message']} ({item['confidence']}% confidence)",
                item["file"],
                item["line"],
                "MEDIUM" if item["confidence"] == 100 else "LOW",
            )
    return {"rules": list(rules.values()), "issues": issues}


def summary(metrics: dict, findings: list[dict]) -> None:
    save("external-issues.json", convert(metrics, findings))
    rows = []
    for path, data in sorted(metrics.items(), key=lambda pair: pair[1]["mi"]):
        ranks = [b["rank"] for b in data["blocks"]]
        distribution = " / ".join(str(ranks.count(rank)) for rank in "ABCDEF")
        rows.append(
            f"<tr><td>{escape(path)}</td><td>{data['mi']:.1f}</td><td>{distribution}</td>"
            f"<td>{data['halstead']['volume']:.1f}</td></tr>"
        )
    unused = [
        f"<li>{escape(i['file'])}:{i['line']} · {escape(i['message'])} ({i['confidence']}%)</li>"
        for i in sorted(findings, key=lambda x: -x["confidence"])
    ]
    page = f"""<!doctype html><html lang="it"><meta charset="utf-8"><title>AgentDojo · examples</title>
    <style>body{{font:16px system-ui;margin:4%;color:#18334a}}th,td{{padding:.5em;text-align:left}}
    tr:nth-child(even){{background:#edf5fa}}a{{color:#00695c}}table{{width:100%}}</style>
    <h1>AgentDojo · {len(rows)} file Python</h1>
    <a href="http://127.0.0.1:9000/dashboard?id=agentdojo-examples">SonarQube</a> ·
    <a href="coverage-html/index.html">Ultima copertura</a> · <a href="pytest.xml">Ultimi test</a> ·
    <a href="ruff.json">Ruff</a> · <a href="pylint.txt">Pylint</a> · <a href="radon.json">Radon</a>
    <h2>Manutenibilità e complessità</h2><table><tr><th>File</th><th>MI</th>
    <th>Blocchi A / B / C / D / E / F</th><th>Volume Halstead</th></tr>{"".join(rows)}</table>
    <h2>Vulture · {len(unused)} segnalazioni da verificare</h2><ol>{"".join(unused)}</ol></html>"""
    (REPORTS / "index.html").write_text(page, encoding="utf-8")
