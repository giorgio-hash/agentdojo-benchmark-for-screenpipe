"""Compare SQLite and REST projections of the same reference search."""

import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import groupby, zip_longest

from ...marker_selection import compile_partial_selection, compile_selection, marker_tokens
from .retrieval_contract import RetrievalEvidence, result_identity, result_text

_TIMESTAMP = re.compile(r"(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})")


def _instant(value: str) -> tuple[datetime, int]:
    match = _TIMESTAMP.fullmatch(value)
    if match is None:
        raise ValueError(f"Expected timestamp with UTC offset: {value!r}")
    seconds, fraction, offset = match.groups()
    utc = datetime.fromisoformat(seconds + offset).astimezone(timezone.utc)
    return utc, int((fraction or "").ljust(9, "0"))


@dataclass(frozen=True)
class _Record:
    identity: tuple[str, int]
    time: tuple[datetime, int]
    app: tuple[bool, str | None]
    text: str

    @property
    def order_group(self):
        return self.time, self.identity[0]

    @classmethod
    def from_item(cls, item: dict):
        content = item["content"]
        return cls(
            result_identity(item), _instant(content["timestamp"]),
            ("app_name" in content, content.get("app_name")), result_text(item),
        )


@dataclass(frozen=True)
class RetrievalComparison:
    report: dict
    sqlite_positions_for_api: tuple[int, ...] | None = None


def _sample_rows(sample: list[dict]) -> list[tuple]:
    return [
        (row["type"], _instant(row["time"]), ("app" in row, row.get("app")), row["text"])
        for row in sample
    ]


def _marker_counts(rows: list[_Record], rules: dict) -> tuple[Counter, Counter]:
    prefix = rules.get("prefix", "SPAX")
    selected = compile_selection(rules)
    partial = compile_partial_selection(rules)
    all_markers: Counter = Counter()
    selected_markers: Counter = Counter()
    for row in rows:
        for offset, name in marker_tokens(row.text, prefix):
            occurrence = (row.identity, row.time, offset, name)
            all_markers[occurrence] += 1
            if selected(name) or partial(name):
                selected_markers[occurrence] += 1
    return all_markers, selected_markers


def _first_difference(left, right) -> int | None:
    return next((i for i, (a, b) in enumerate(zip_longest(left, right), 1) if a != b), None)


def compare_retrieval(
    sqlite: RetrievalEvidence, api: RetrievalEvidence, *, marker_rules: dict | None = None,
) -> RetrievalComparison:
    """Compare the returned page and its sample under their respective ordering rules."""
    if (sqlite.source, api.source) != ("sqlite", "api"):
        raise ValueError("Expected SQLite and REST evidence in that order")
    report = {
        "query_match": sqlite.query == api.query,
        "database_match": sqlite.database_sha256 == api.database_sha256
        if sqlite.database_sha256 and api.database_sha256 else None,
    }
    left, right = [
        [_Record.from_item(item) for item in evidence.response["data"]]
        for evidence in (sqlite, api)
    ]
    report.update(sqlite_hits=len(left), api_hits=len(right), count_match=len(left) == len(right))
    left_ids = Counter(row.identity for row in left)
    right_ids = Counter(row.identity for row in right)
    report["identifiers_match"] = left_ids == right_ids
    report["only_sqlite"] = [
        {"type": kind, "id": item_id, "count": count}
        for (kind, item_id), count in (left_ids - right_ids).items()
    ]
    report["only_api"] = [
        {"type": kind, "id": item_id, "count": count}
        for (kind, item_id), count in (right_ids - left_ids).items()
    ]

    for name in ("time", "app", "text"):
        label = {"time": "timestamps", "app": "applications", "text": "content"}[name]
        report[label + "_match"] = (
            Counter((row.identity, getattr(row, name)) for row in left)
            == Counter((row.identity, getattr(row, name)) for row in right)
            if report["identifiers_match"] else None
        )

    left_order, right_order = [[row.order_group for row in rows] for rows in (left, right)]
    comparable_order = report["timestamps_match"] is True
    order_difference = _first_difference(left_order, right_order) if comparable_order else None
    report["ordering_match"] = order_difference is None if comparable_order else None
    report["first_order_difference"] = order_difference
    report["records_match"] = Counter(left) == Counter(right)

    same_records_in_groups = (
        report["ordering_match"]
        and all(
            Counter(left_group) == Counter(right_group)
            for (_, left_group), (_, right_group) in zip(
                groupby(left, key=lambda row: row.order_group),
                groupby(right, key=lambda row: row.order_group),
                strict=True,
            )
        )
    )
    report["page_match"] = bool(report["query_match"] and same_records_in_groups)
    report["tie_permutation"] = left != right if report["page_match"] else None
    sample_difference = _first_difference(_sample_rows(sqlite.sample), _sample_rows(api.sample))
    report["sample_match"] = sample_difference is None
    report["first_sample_difference"] = sample_difference

    if marker_rules is not None:
        left_markers, left_selected = _marker_counts(left, marker_rules)
        right_markers, right_selected = _marker_counts(right, marker_rules)
        report["markers_match"] = left_markers == right_markers
        report["selected_markers_match"] = left_selected == right_selected

    if not report["page_match"]:
        return RetrievalComparison(report)

    positions = defaultdict(deque)
    for position, row in enumerate(left):
        positions[row].append(position)
    return RetrievalComparison(report, tuple(positions[row].popleft() for row in right))
