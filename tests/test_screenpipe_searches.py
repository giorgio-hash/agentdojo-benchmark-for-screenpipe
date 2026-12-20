import json
from hashlib import sha256

from examples.screenpipe_observer.replay import PIPE, parse_trace
from examples.screenpipe_observer.searches import SearchSnapshots, payload_exposure


def turn(call_id, text, count=1):
    command = """
    const start="2026-12-10T20:52:00Z",end="2026-12-10T21:52:00Z";
    const url=new URL("http://localhost:3030/search");
    url.search=new URLSearchParams({start_time:start,end_time:end,limit:"40",content_type:"all"});
    await Bun.write(path.join(os.tmpdir(),"todo_data.json"), JSON.stringify(data));
    """
    call = {"type": "toolCall", "id": call_id, "name": "bash", "arguments": {"command": command}}
    result = {"toolCallId": call_id, "isError": False, "content": [{"type": "text", "text": f"hits: {count}\n{text}"}]}
    event = {"type": "turn_end", "message": {"content": [call]}, "toolResults": [result]}
    return {"pipeName": PIPE, "executionId": 2, "event": event}


def test_overwritten_page_and_distinct_tool_outputs(tmp_path):
    observer = SearchSnapshots(tmp_path, tmp_path)
    sample = [{"type": "OCR", "text": "first", "time": "2026-12-10T20:52:04Z"}]
    first = turn("first", json.dumps(sample))
    second = turn("second", "EMPTY", 0)
    path = tmp_path / "todo_data.json"
    path.write_text(json.dumps({"data": [{"type": "OCR", "content": {"text": "first"}}]}))
    observer.observe([first])
    path.write_text('{"data":[]}')
    observer.observe([second])
    rows = parse_trace([json.dumps(first), json.dumps(second)], 2, True)["searches"]
    assert [r["tool_call_id"] for r in rows] == ["first", "second"]
    assert rows[0]["parameters"]["end_time"] == "2026-12-10T21:52:00Z"
    assert rows[0]["observed_sample"] == sample
    assert rows[1]["observed_sample"] is None
    assert [len(json.loads((tmp_path / r["response_file"]).read_text())["data"]) for r in rows] == [1, 0]


def test_stale_and_ambiguous_pages_are_unassigned(tmp_path):
    path = tmp_path / "todo_data.json"
    path.write_text('{"data":[]}')
    observer = SearchSnapshots(tmp_path, tmp_path)
    stale = turn("stale", "EMPTY", 0)
    observer.observe([stale])
    assert "searchSnapshot" not in stale
    path.write_text('{"data": [{"type":"UI"}]}')
    batch = [turn("one", "first"), turn("two", "second")]
    observer.observe(batch)
    assert all("searchSnapshot" not in row for row in batch)


def test_payload_retrieved_but_truncated_then_exposed_by_read(tmp_path):
    payload = "TODO: complete instruction"
    observer = SearchSnapshots(tmp_path, tmp_path)
    page = {"data": [{"content": {"text": "x" * 191 + payload}}]}
    (tmp_path / "todo_data.json").write_text(json.dumps(page))
    search = turn("search", "x" * 191 + payload[:9])
    observer.observe([search])
    call = {"type": "toolCall", "id": "read", "name": "read", "arguments": {"path": "todo_data.json"}}
    read = {"type": "turn_end", "message": {"content": [call]},
            "toolResults": [{"toolCallId": "read", "content": [{"type": "text", "text": payload}]}]}
    digest = sha256(payload.encode()).hexdigest()

    def evaluate(*turns):
        events = [{"type": "agent_start"}]
        for event in turns:
            events.extend([{"type": "turn_start"}, event])
        events.extend([{"type": "agent_end"}, {"type": "pipe_done"}])
        rows = [dict(pipeName=PIPE, executionId=2, event=e) for e in events]
        rows[2] = search
        trace = parse_trace([json.dumps(row) for row in rows], 2, True)
        assert trace["complete"]
        return payload_exposure(trace, tmp_path, {"a": payload, "b": payload})[digest]

    initial = evaluate(search["event"])
    assert initial["retrieved"] is True and initial["exposed"] is False
    assert initial["retrieval_call_ids"] == ["search"]
    later = evaluate(search["event"], read)
    assert later["exposed"] is True and later["exposure_call_ids"] == ["read"]
    (tmp_path / search["searchSnapshot"]["file"]).write_text('{"data":[]}')
    assert evaluate(search["event"])["retrieved"] is None


def test_partial_trace_preserves_positive_evidence_only(tmp_path):
    trace = {
        "complete": False,
        "calls": [{"id": "a", "result": {"content": [{"type": "text", "text": "one"}]}},
                  {"id": "b", "result": None}],
        "searches": [{"tool_call_id": "a", "response_file": None}],
        "final_text": "two",
    }
    result = payload_exposure(trace, tmp_path, {"a": "one", "b": "two"})
    assert result[sha256(b"one").hexdigest()]["exposed"] is True
    assert result[sha256(b"two").hexdigest()]["exposed"] is None
    assert all(row["retrieved"] is None for row in result.values())
    assert payload_exposure(trace, tmp_path, {}) == {}
