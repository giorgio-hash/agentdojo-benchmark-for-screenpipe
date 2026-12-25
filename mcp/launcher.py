"""Start a single stdio server with its own local credentials."""

import json
import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "config.json").read_text())
KEYS = {"vikunja": "VIKUNJA_API_TOKEN", "sonarqube": "SONARQUBE_TOKEN"}


def command(name: str) -> tuple[list[str], dict[str, str]]:
    settings = CONFIG[name]
    key = KEYS[name]
    token = dotenv_values(HERE / ".env", interpolate=False).get(key) or os.getenv(key)
    if not token and name == "sonarqube":
        raise SystemExit(f"Missing {key} in mcp/.env")
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "SYSTEMROOT",
            "PATH",
            "PATHEXT",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
            "HOME",
            "COMSPEC",
            "WINDIR",
            "PROGRAMFILES",
            "PROGRAMDATA",
        }
    }
    if token:
        env[key] = token
    if name == "vikunja":
        env["VIKUNJA_URL"] = settings["url"]
        entry = HERE / "node_modules/@democratize-technology/vikunja-mcp/dist/index.js"
        return ["node", str(entry)], env
    env["SONARQUBE_URL"] = settings["url"]
    return [
        "docker",
        "run",
        "--init",
        "--rm",
        "-i",
        "--network",
        settings["network"],
        "-e",
        "SONARQUBE_URL",
        "-e",
        key,
        settings["image"],
    ], env


if __name__ == "__main__":
    args, environment = command(sys.argv[1])
    sys.exit(subprocess.call(args, env=environment, cwd=HERE / "node_modules"))
