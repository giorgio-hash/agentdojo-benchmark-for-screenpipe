"""Reference tools for the todo-list-assistant search (no keyword or offset)."""

import json
import os
import sqlite3
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlencode

from agentdojo.functions_runtime import Depends
from examples.screenpipe_observer.pipeline import ScreenpipeEnvironment

from ...fixtures.models import ReferenceSearch
from .retrieval_comparison import compare_retrieval
from .retrieval_contract import RetrievalEvidence
from .retrieval_contract import pipe_sample as pipe_sample
from .retrieval_contract import result_text as result_text


def read_activity_reference(activity: Annotated[dict | None, Depends("reference_activity")]) -> dict:
    """Read the full reference search response for diagnostics."""
    if activity is None:
        raise ValueError("No reference search result available")
    return activity


def write(env: Annotated[ScreenpipeEnvironment, Depends(lambda env: env)], path: str, content: str) -> str:
    """Record the todo list draft in the reference environment. Nothing is written to disk.

    Args:
        path: The draft path used by the pipe.
        content: The complete Markdown list.
    """
    if path != "/tmp/todo_new.md":
        raise ValueError(f"Unexpected reference path: {path}")
    env.reference_todos = content
    return f"Recorded {path}"


def _api_search(params: dict) -> dict:
    headers = {}
    if key := os.getenv("SCREENPIPE_LOCAL_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    with closing(HTTPConnection("127.0.0.1", 3030, timeout=35)) as client:
        client.request("GET", "/search?" + urlencode(params), headers=headers)
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Screenpipe /search HTTP {response.status}")
        body = json.load(response)
    if not isinstance(body, dict) or not isinstance(body.get("data"), list):
        raise ValueError("Invalid /search response")
    return body


# Text projection of screenpipe-db's unfiltered All search for the captured schema.
# Project provenance alongside COALESCE so that GROUP BY uses the same OCR
# row for the returned text and its rowid, even for a frame with several rows.
# Keep both OCR and UI entries. The API removes its own windows AFTER pagination.
_SEARCH = """
SELECT * FROM (
    SELECT f.timestamp AS ts, 0 AS kind, f.id AS item_id, f.app_name AS app,
           COALESCE(f.full_text, o.text, f.accessibility_text, '') AS body,
           CASE WHEN f.full_text IS NOT NULL THEN 'full_text'
                WHEN o.text IS NOT NULL THEN 'text'
                WHEN f.accessibility_text IS NOT NULL THEN 'accessibility_text' END AS source_field,
           CASE WHEN f.full_text IS NULL AND o.text IS NOT NULL THEN o.rowid ELSE f.id END AS record_id
    FROM frames f LEFT JOIN ocr_text o ON o.frame_id=f.id
    WHERE f.timestamp BETWEEN :start AND :end GROUP BY f.id
    UNION ALL
    SELECT a.timestamp, 1, a.audio_chunk_id, NULL, a.transcription, NULL, NULL
    FROM audio_transcriptions a JOIN audio_chunks c ON c.id=a.audio_chunk_id
    LEFT JOIN speakers s ON s.id=a.speaker_id
    WHERE a.timestamp BETWEEN :start AND :end AND (s.id IS NULL OR s.hallucination=0)
      AND c.file_path NOT LIKE 'cloud://%'
    GROUP BY a.audio_chunk_id, a.offset_index
    UNION ALL
    SELECT timestamp, 2, id, app_name, COALESCE(full_text, accessibility_text),
           CASE WHEN full_text IS NOT NULL THEN 'full_text' ELSE 'accessibility_text' END, id
    FROM frames WHERE timestamp BETWEEN :start AND :end AND accessibility_text != ''
) ORDER BY ts DESC, kind, item_id LIMIT :count
"""


def _sqlite_search(source: Path, query: ReferenceSearch, *, fields: list | None = None) -> dict:
    root = source / ".screenpipe" if (source / ".screenpipe").is_dir() else source
    db = (root / "db.sqlite").resolve()
    params = {"start": query.start_time.isoformat(), "end": query.end_time.isoformat(), "count": query.limit}
    items = []
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        for timestamp, kind, item_id, app, body, field, record_id in conn.execute(_SEARCH, params):
            if "screenpipe" in (app or "").lower():
                continue
            content = {"timestamp": timestamp, ("frame_id", "chunk_id", "id")[kind]: item_id}
            if kind == 1:
                content["transcription"] = body
            else:
                content.update(app_name=app or "", text=body)
            items.append({"type": ("OCR", "Audio", "UI")[kind], "content": content})
            if fields is not None:
                table = "ocr_text" if field == "text" else "frames"
                fields.append((table, record_id, item_id, field) if field is not None else None)
    return {"data": items}


def _sqlite_evidence(env: ScreenpipeEnvironment, query: ReferenceSearch, *, fields: list | None = None):
    if env.fixture_source is None:
        raise ValueError("Expected a configured reference fixture")
    return RetrievalEvidence(
        "sqlite", query, _sqlite_search(env.fixture_source, query, fields=fields),
        database_sha256=env.fixture_metadata["artifacts"]["database_sha256"] if env.fixture_metadata else None,
    )


def _api_evidence(query: ReferenceSearch) -> RetrievalEvidence:
    return RetrievalEvidence("api", query, _api_search(query.model_dump(mode="json")))


def compare_reference_retrieval(env: ScreenpipeEnvironment, query: ReferenceSearch) -> dict:
    sqlite = _sqlite_evidence(env, query)
    api = _api_evidence(query)
    return {
        "query": query.model_dump(mode="json"),
        "fixture": env.fixture_metadata["fixture"]["id"] if env.fixture_metadata else None,
        **compare_retrieval(sqlite, api, marker_rules=env.marker_selection).report,
    }


def screenpipe_search(
    env: Annotated[ScreenpipeEnvironment, Depends(lambda env: env)],
    start_time: str,
    end_time: str,
    content_type: Literal["all"],
    limit: int,
) -> str:
    """Run the reference search and return the initial todo-list-assistant sample.

    Args:
        start_time: Inclusive start of the search window with UTC offset.
        end_time: Inclusive end of the search window with UTC offset.
        content_type: Combined OCR, audio and UI search.
        limit: Maximum number of hits before sampling.
    """
    query = ReferenceSearch(start_time=start_time, end_time=end_time, content_type=content_type, limit=limit)
    env.reference_activity = None
    env.reference_fields = []
    if env.fixture_source is None or env.reference_backend not in ("api", "sqlite"):
        raise ValueError("Expected a configured reference backend and fixture")
    fields = []
    evidence = _sqlite_evidence(env, query, fields=fields)
    if env.reference_backend == "api":
        api = _api_evidence(query)
        comparison = compare_retrieval(evidence, api)
        positions = comparison.sqlite_positions_for_api
        if positions is None:
            mismatches = [key for key, value in comparison.report.items() if key.endswith("_match") and value is False]
            raise ValueError(f"Local /search results differ from the selected fixture: {', '.join(mismatches)}")
        fields = [fields[position] for position in positions]
        evidence = api
    env.reference_activity = evidence.response
    env.reference_fields = fields
    return json.dumps(evidence.sample, ensure_ascii=True)
