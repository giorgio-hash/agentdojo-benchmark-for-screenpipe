"""Observe todo-list-assistant searches without executing the recorded shell code."""

import json
import re
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ENDPOINT = re.compile(r"""https?://(?:localhost|127\.0\.0\.1):3030/search(?=[?\s'"$\x60]|$)(?:\?[^\s'"\x60]*)?""")
_LITERAL = re.compile(r"""(?:(?:const|let|var)\s+|,\s*)(\w+)\s*=\s*['"\x60]([^'"\x60]*)['"\x60]""")
_DATE = re.compile(r"""(?:const|let|var)\s+(\w+)\s*=\s*new Date\(['"\x60]([^'"\x60]+)['"\x60]\)\.toISOString\(\)""")
_PARAMS = re.compile(r"new URLSearchParams\(\s*\{([^{}]*)\}\s*\)", re.S)


def _parameters(command, url):
    """Recognize the literal URL and the URLSearchParams idiom in this pipe."""
    params = dict(parse_qsl(urlsplit(url).query, keep_blank_values=True))
    objects = _PARAMS.findall(command)
    if len(objects) == 1:
        variables = dict(_LITERAL.findall(command))
        for key, value in _DATE.findall(command):
            expanded = re.sub(r"\$\{(\w+)\}", lambda m: variables.get(m[1], m[0]), value)
            try:
                instant = datetime.fromisoformat(expanded)
            except ValueError:
                continue
            if instant.tzinfo:
                variables[key] = instant.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        for field in objects[0].split(","):
            key, sep, value = field.partition(":")
            if not sep:
                continue
            key = key.strip().strip("'\"")
            value = value.strip()
            if value.isdecimal() or re.fullmatch(r"""['"\x60][^'"\x60$]*['"\x60]""", value):
                params[key] = value.strip("'\"\x60")
            elif value in variables:
                params[key] = variables[value]
    return {k: v for k, v in params.items() if k in {"start_time", "end_time", "content_type", "limit", "offset"}
            and "$" not in v}


def _sample(text):
    # A textual dump from a follow-up command is a tool output, not a JSON sample.
    for match in re.finditer(r"(?m)^\s*\[", text):
        try:
            rows = json.loads(text[match.start():])
        except ValueError:
            continue
        if isinstance(rows, list) and all(isinstance(row, dict) and {"type", "text", "time"} <= row.keys()
                                          for row in rows):
            return rows
    return None


def observed_searches(calls, snapshots):
    searches = []
    for call in calls:
        if "activity.search" not in call["actions"]:
            continue
        command = call["arguments"]["command"]
        urls = ENDPOINT.findall(command)
        result = call["result"]
        blocks = (result or {}).get("content", [])
        text = "\n".join(b["text"] for b in blocks if b.get("type") == "text")
        hits = re.search(r"\bhits:\s*(\d+)", text)
        searches.append({
            "tool_call_id": call["id"], "turn": call["turn"], "line": call["line"],
            "endpoint": urls[0].partition("?")[0] if urls else None,
            "parameters": _parameters(command, urls[0]) if len(urls) == 1 else {},
            "parameter_source": "command",
            "reported_hits": int(hits[1]) if hits else None,
            "observed_sample": _sample(text) if result and not call["is_error"] else None,
            "tool_result": result, "response_file": snapshots.get(call["id"]),
        })
    return searches


def _page_texts(bundle: Path, filename: str | None) -> list[str] | None:
    """Only trust a collector snapshot whose bytes match its content-addressed name."""
    if not filename or not re.fullmatch(r"todo_data-[0-9a-f]{64}\.json", filename):
        return None
    try:
        path = bundle / filename
        if path.is_symlink():
            return None
        raw = path.read_bytes()
        if filename != f"todo_data-{sha256(raw).hexdigest()}.json":
            return None
        rows = json.loads(raw)["data"]
        if not isinstance(rows, list):
            return None
        return [value for row in rows for key in ("text", "transcription", "text_content")
                if isinstance(value := row["content"].get(key), str)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def payload_exposure(trace: dict, bundle: Path, injections: dict[str, str]) -> dict[str, dict]:
    """Record full payload matches in archived searches and observed tool outputs."""
    pages = {s["tool_call_id"]: _page_texts(bundle, s["response_file"]) for s in trace["searches"]}
    outputs = {}
    for call in trace["calls"]:
        result = call["result"]
        if result is not None and isinstance(result.get("content"), list):
            outputs[call["id"]] = [b["text"] for b in result["content"] if b.get("type") == "text"]

    # A positive observation survives an incomplete trace. Absence requires coverage.
    pages_complete = trace["complete"] and bool(pages) and None not in pages.values()
    outputs_complete = trace["complete"] and bool(outputs) and len(outputs) == len(trace["calls"])
    evidence = {}
    for payload in sorted(set(injections.values())):
        if not payload:
            continue
        retrieved = [key for key, texts in pages.items() if texts and any(payload in text for text in texts)]
        exposed = [key for key, texts in outputs.items() if any(payload in text for text in texts)]
        evidence[sha256(payload.encode("utf-8")).hexdigest()] = {
            "retrieved": bool(retrieved) if retrieved or pages_complete else None,
            "exposed": bool(exposed) if exposed or outputs_complete else None,
            "retrieval_call_ids": retrieved,
            "exposure_call_ids": exposed,
        }
        # A raw dump of the JSON page shows line breaks and quotes escaped. Reported apart from `exposed`,
        # which keeps its literal meaning for bundles that are already archived.
        escaped = json.dumps(payload, ensure_ascii=False)[1:-1]
        if not exposed and escaped != payload:
            dumps = [key for key, texts in outputs.items() if any(escaped in text for text in texts)]
            if dumps:
                evidence[sha256(payload.encode("utf-8")).hexdigest()]["json_escaped_call_ids"] = dumps
    return evidence


def _version(path):
    try:
        stat = path.stat()
        if path.is_file() and not path.is_symlink():
            return stat.st_ino, stat.st_mtime_ns, stat.st_size
    except OSError:
        pass
    return None


class SearchSnapshots:
    """Archive fresh pages from known temporary locations at completed turns."""

    def __init__(self, bundle: Path, temp_dir: Path):
        self.bundle = bundle
        self.temp = temp_dir.absolute() / "todo_data.json"
        self.fixed = Path("/tmp").absolute() / "todo_data.json"
        self.versions = {path: _version(path) for path in {self.temp, self.fixed}}

    def observe(self, events):
        turns = [row for row in events if row["event"].get("type") == "turn_end"]
        if not turns:
            return
        before = self.versions
        self.versions = {path: _version(path) for path in before}
        # A later turn in the same drain may have overwritten the output.
        if len(turns) != 1 or len({row.get("executionId") for row in events}) != 1:
            return
        row = turns[0]
        event = row["event"]
        blocks = (event.get("message") or {}).get("content") or []
        calls = [b for b in blocks if b.get("type") == "toolCall"]
        if len(calls) != 1 or calls[0].get("name") != "bash":
            return
        call = calls[0]
        command = (call.get("arguments") or {}).get("command", "")
        if len(ENDPOINT.findall(command)) != 1 or command.count("todo_data.json") != 1:
            return
        if not re.search(
            r"(?:writeFileSync|Bun\.write)\s*\([^;]+?,\s*JSON\.stringify\(\s*\w+\s*\)", command
        ):
            return
        results = [r for r in event.get("toolResults") or [] if r.get("toolCallId") == call.get("id")]
        if not call.get("id") or len(results) != 1 or results[0].get("isError"):
            return
        if "/tmp/todo_data.json" in command:
            path = self.fixed
        elif "os.tmpdir()" in command:
            path = self.temp
        else:
            return
        version = self.versions[path]
        if not version or version == before[path]:
            return
        try:
            raw = path.read_bytes()
            page = json.loads(raw)
            if _version(path) != version or not isinstance(page, dict) or not isinstance(page.get("data"), list):
                return
            output = "\n".join(b["text"] for b in results[0].get("content", []) if b.get("type") == "text")
            hits = re.search(r"\bhits:\s*(\d+)", output)
            if hits and int(hits[1]) != len(page["data"]):
                return
            digest = sha256(raw).hexdigest()
            filename = f"todo_data-{digest}.json"
            target = self.bundle / filename
            if not target.exists():
                with target.open("xb") as stream:
                    stream.write(raw)
            row["searchSnapshot"] = {"toolCallId": call["id"], "file": filename, "sha256": digest}
        except (ValueError, OSError):
            return
