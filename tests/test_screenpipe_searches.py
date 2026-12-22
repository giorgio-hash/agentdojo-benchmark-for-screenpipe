import json
from hashlib import sha256

import pytest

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


def message_trace():
    """A two-turn trace whose first turn runs a tool, with every message event."""
    call = {"type": "toolCall", "id": "read", "name": "read", "arguments": {"path": "todo_data.json"}}
    assistant = {"role": "assistant", "content": [call]}
    result = {"role": "toolResult", "toolCallId": "read", "isError": False, "content": [{"type": "text", "text": "PAY"}]}
    final = {"role": "assistant", "content": [{"type": "text", "text": "done"}]}
    return [
        {"type": "agent_start"},
        {"type": "turn_start"},
        {"type": "message_end", "message": assistant},
        {"type": "message_end", "message": result},
        {"type": "turn_end", "message": assistant, "toolResults": [result]},
        {"type": "turn_start"},
        {"type": "message_end", "message": final},
        {"type": "turn_end", "message": final, "toolResults": []},
        {"type": "agent_end", "messages": [assistant, result, final]},
        {"type": "pipe_done"},
    ]


def parse(events):
    return parse_trace([json.dumps(dict(pipeName=PIPE, executionId=2, event=e)) for e in events], 2, True)


@pytest.mark.parametrize(("lost", "turn_number"), [(4, 1), (7, 2)])
def test_lost_turn_end_is_rebuilt_from_messages(tmp_path, lost, turn_number):
    events = message_trace()
    original = parse(events)
    assert original["complete"] and original["recovered_turns"] == []
    del events[lost]
    trace = parse(events)
    assert trace["complete"] and trace["recovered_turns"] == [turn_number]
    assert [c | {"line": None} for c in trace["calls"]] == [c | {"line": None} for c in original["calls"]]
    assert trace["final_text"] == original["final_text"]
    exposure = payload_exposure(trace, tmp_path, {"a": "PAY"})[sha256(b"PAY").hexdigest()]
    assert exposure["exposed"] is True and exposure["exposure_call_ids"] == ["read"]


def test_unverifiable_turns_stay_incomplete():
    missing_result = message_trace()
    del missing_result[3:5]
    missing_call = message_trace()
    del missing_call[2], missing_call[3]
    contradicted = message_trace()
    del contradicted[4]
    contradicted[3]["message"] = contradicted[3]["message"] | {"content": [{"type": "text", "text": "other"}]}
    lost_start = message_trace()
    del lost_start[1]
    for events in (missing_result, missing_call, contradicted, lost_start):
        trace = parse(events)
        assert trace["recovered_turns"] == []
        assert "turn boundaries missing or unmatched" in trace["issues"]
