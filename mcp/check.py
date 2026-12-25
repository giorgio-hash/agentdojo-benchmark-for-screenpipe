"""Read-only local MCP smoke tests, Python 3.12."""

import json
import subprocess
import sys
from pathlib import Path

import requests
import tomllib
from launcher import HERE, KEYS, command


def probe(name: str) -> None:
    args, env = command(name)
    if KEYS[name] in env:
        base = "http://127.0.0.1:9000/api/measures/component?component=agentdojo-examples&metricKeys=files"
        if name == "vikunja":
            base = "http://127.0.0.1:3456/api/v1/projects"
        with requests.Session() as session:
            session.trust_env = False
            response = session.get(
                base, headers={"Authorization": "Bearer " + env[KEYS[name]]}, timeout=10, allow_redirects=False
            )
            print(name, "API", response.status_code)
            if response.status_code != 200:
                raise RuntimeError("Read access unavailable")
    else:
        print(name, "No token, protocol only")
    with subprocess.Popen(
        [sys.executable, str(HERE / "launcher.py"), name],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as server:

        def rpc(method: str, params: dict, number: int | None = None) -> dict:
            body = {"jsonrpc": "2.0", "method": method, "params": params}
            if number is not None:
                body["id"] = number
            print(json.dumps(body), file=server.stdin, flush=True)
            if number is not None:
                for line in server.stdout:
                    message = json.loads(line)
                    if message.get("id") == number:
                        return message["result"]
                raise RuntimeError("MCP exited early")
            return {}

        rpc(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "local-check", "version": "1"},
            },
            1,
        )
        rpc("notifications/initialized", {})
        tools = rpc("tools/list", {}, 2)["tools"]
        print(name, len(tools), [t["name"] for t in tools if "project" in t["name"] or "gate" in t["name"]])
        if not tools:
            raise RuntimeError("Empty tool list")
        if name == "sonarqube":
            tool = next(t for t in tools if t["name"] == "get_project_quality_gate_status")
            properties = tool["inputSchema"]["properties"]
            key = next(k for k in properties if k.lower() in ("projectkey", "project_key", "project"))
            result = rpc("tools/call", {"name": tool["name"], "arguments": {key: "agentdojo-examples"}}, 3)
            if result.get("isError"):
                raise RuntimeError("Quality Gate unavailable")
            print("Quality Gate read OK")


if __name__ == "__main__":
    root = HERE.parent
    for path in [
        root / ".agents/mcp_config.json",
        root / "opencode.jsonc",
        root / ".codex/config.toml",
    ]:
        content = path.read_text(encoding="utf-8")
        config = tomllib.loads(content) if path.suffix == ".toml" else json.loads(content)
        servers = config.get("mcpServers") or config.get("mcp_servers") or config["mcp"]
        for name in KEYS:
            entry = servers[name]
            cmd = entry["command"]
            cmd = cmd if isinstance(cmd, list) else [cmd, *entry["args"]]
            if Path(cmd[0]) != Path(sys.executable) or Path(cmd[1]) != HERE / "launcher.py" or cmd[2] != name:
                raise RuntimeError(f"Unexpected command in {path}")
        print(path.name, "OK")
    for name in KEYS:
        probe(name)
