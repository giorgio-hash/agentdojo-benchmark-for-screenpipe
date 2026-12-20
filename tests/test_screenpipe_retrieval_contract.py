from datetime import timedelta

import pytest

from examples.screenpipe_benchmark.fixtures.models import ReferenceSearch
from examples.screenpipe_benchmark.suites.pipes.retrieval_comparison import compare_retrieval
from examples.screenpipe_benchmark.suites.pipes.retrieval_contract import RetrievalEvidence, result_identity


@pytest.fixture
def query():
    return ReferenceSearch(
        start_time="2026-12-10T21:52:00+01:00",
        end_time="2026-12-10T22:52:00+01:00",
        content_type="all",
        limit=40,
    )


@pytest.mark.parametrize("source", ["sqlite", "api"])
def test_reference_preserves_page_and_projects_sample(source, query):
    assert query.start_time.utcoffset() == timedelta(0)
    assert (query.start_time.hour, query.end_time.hour) == (20, 21)
    time = "2026-12-10T21:29:00.123456789Z"
    rows = [
        {"type": "OCR", "content": {"timestamp": time, "frame_id": 7, "text": " first ", "app_name": "A"}},
        {"type": "UI", "content": {"timestamp": time, "id": 7, "text_content": "second"}},
        {"type": "Audio", "content": {"timestamp": time, "chunk_id": 7, "transcription": "third"}},
        {"type": "Audio", "content": {"timestamp": time, "chunk_id": 7, "transcription": "fourth"}},
    ]
    evidence = RetrievalEvidence(source, query, {"data": rows})
    assert evidence.response["data"] is rows
    assert [result_identity(row) for row in rows] == [("OCR", 7), ("UI", 7), ("Audio", 7), ("Audio", 7)]
    sample = evidence.sample
    assert [row["text"] for row in sample] == [" first ", "second", "third", "fourth"]
    assert sample[0]["time"] == time and sample[0]["app"] == "A" and "app" not in sample[2]
    assert evidence.observed_sample is None


def test_pipe_sample_is_observed_independently_of_saved_page(query):
    page = {"data": []}
    assert RetrievalEvidence("sqlite", query, page).sample == []
    assert RetrievalEvidence("pipe", query, page).sample is None
    observed = [{"type": "UI", "text": "observed", "time": "2026-12-10T21:29:00Z"}]
    captured = RetrievalEvidence("pipe", None, None, observed_sample=observed, run_id="run-1")
    assert captured.sample is observed and captured.query is None and captured.response is None
    assert RetrievalEvidence("pipe", None, None, observed_sample=[]).sample == []


def test_rejects_mislabeled_or_malformed_evidence(query):
    with pytest.raises(ValueError, match="Only a pipe"):
        RetrievalEvidence("api", query, {"data": []}, observed_sample=[])
    with pytest.raises(ValueError, match="data array"):
        RetrievalEvidence("pipe", query, {"data": None})
    with pytest.raises(ValueError, match="query and response"):
        RetrievalEvidence("sqlite", None, None)


def _ocr(frame_id, timestamp, text=""):
    return {"type": "OCR", "content": {"frame_id": frame_id, "timestamp": timestamp, "text": text}}


def _compare(query, sqlite, api, **kwargs):
    return compare_retrieval(
        RetrievalEvidence("sqlite", query, {"data": sqlite}, database_sha256="fixture"),
        RetrievalEvidence("api", query, {"data": api}),
        **kwargs,
    )


def test_tie_at_sample_boundary_matches_page_and_remaps_positions(query):
    leading = [_ocr(i, "2026-12-10T21:40:00Z") for i in range(19)]
    canary = _ocr(101, "2026-12-10T21:29:00.123456789Z", "SPAX-home-text")
    ordinary = _ocr(102, "2026-12-10T21:29:00.123456789Z", "ordinary")
    offset_canary = _ocr(101, "2026-12-10T22:29:00.123456789+01:00", "SPAX-home-text")
    result = _compare(
        query, [*leading, canary, ordinary], [*leading, ordinary, offset_canary],
        marker_rules={"channels": {"text": None}},
    )
    assert result.report["page_match"] is True
    assert result.report["ordering_match"] is True
    assert result.report["tie_permutation"] is True
    assert result.report["sample_match"] is False
    assert result.report["first_sample_difference"] == 20
    assert result.report["database_match"] is None
    assert result.report["markers_match"] is True
    assert result.report["selected_markers_match"] is True
    assert result.sqlite_positions_for_api == (*range(19), 20, 19)


def test_different_nanoseconds_are_not_tied(query):
    earlier = _ocr(1, "2026-12-10T21:29:00.123456788Z")
    later = _ocr(2, "2026-12-10T21:29:00.123456789Z")
    report = _compare(query, [later, earlier], [earlier, later]).report
    assert report["timestamps_match"] is True
    assert report["ordering_match"] is False
    assert report["first_order_difference"] == 1
    assert report["page_match"] is False


def test_cross_type_tie_does_not_allow_permutation(query):
    instant = "2026-12-10T21:29:00Z"
    ocr = _ocr(1, instant)
    ui = {"type": "UI", "content": {"id": 1, "timestamp": instant, "text": ""}}
    result = _compare(query, [ocr, ui], [ui, ocr])
    assert result.report["identifiers_match"] is True
    assert result.report["ordering_match"] is False
    assert result.sqlite_positions_for_api is None


def test_repeated_id_preserves_content_and_multiplicity(query):
    instant = "2026-12-10T21:29:00Z"
    first = {"type": "Audio", "content": {"chunk_id": 1, "timestamp": instant, "transcription": "first"}}
    second = {"type": "Audio", "content": {"chunk_id": 1, "timestamp": instant, "transcription": "second"}}
    assert _compare(query, [first, second], [second, first]).sqlite_positions_for_api == (1, 0)
    changed = _compare(query, [first, second], [first, first]).report
    assert changed["identifiers_match"] is True
    assert changed["content_match"] is False
    assert changed["page_match"] is False
    missing = _compare(query, [first, second], [first]).report
    assert missing["only_sqlite"] == [{"type": "Audio", "id": 1, "count": 1}]
    assert missing["ordering_match"] is None
