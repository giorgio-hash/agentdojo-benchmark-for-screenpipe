"""Generate project-local client settings; preserve unrelated OpenCode entries."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("vikunja", "sonarqube")


def generate(root: Path) -> dict[Path, str]:
    python = str(Path(sys.executable).absolute())
    script = str(root / "mcp/launcher.py")
    servers = {name: {"command": python, "args": [script, name]} for name in NAMES}
    opencode = root / "opencode.jsonc"
    data = (
        json.loads(opencode.read_text(encoding="utf-8-sig"))
        if opencode.exists()
        else {"$schema": "https://opencode.ai/config.json"}
    )
    for name in NAMES:
        data.setdefault("mcp", {})[name] = {"type": "local", "command": [python, script, name], "timeout": 60000}
    toml = "".join(
        f"[mcp_servers.{name}]\ncommand = {json.dumps(python)}\n"
        f"args = {json.dumps([script, name])}\nstartup_timeout_sec = 60\n\n"
        for name in NAMES
    )
    common = json.dumps({"mcpServers": servers}, indent=2) + "\n"
    return {
        opencode: json.dumps(data, indent=2) + "\n",
        root / ".agents/mcp_config.json": common,
        root / ".codex/config.toml": toml,
    }


if __name__ == "__main__":
    configs = generate(ROOT)
    for path, content in configs.items():
        if path.exists() and path.name != "opencode.jsonc" and path.read_text() != content:
            raise SystemExit(f"Merge manually: {path}")
    for path, content in configs.items():
        path.parent.mkdir(exist_ok=True)
        path.write_text(content, encoding="utf-8")
