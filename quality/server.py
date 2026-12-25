"""Provision the dedicated local SonarQube instance and query its gate."""

import argparse
import os
import secrets
import subprocess
import time
from pathlib import Path

import requests
from dotenv import dotenv_values

ENV = Path("quality/.env")
COMPOSE = ["docker", "compose", "--env-file", str(ENV), "-f", "quality/compose.yaml"]
URL = "http://127.0.0.1:9000"
PROJECT = "agentdojo-examples"


def ensure_map_limit() -> None:
    """Raise the Docker Desktop WSL map limit only when it is below the required minimum."""
    if os.name != "nt":
        return
    wsl = ["wsl.exe", "-d", "docker-desktop", "-u", "root", "--"]
    result = subprocess.run([*wsl, "cat", "/proc/sys/vm/max_map_count"], capture_output=True)
    if result.returncode == 0 and int(result.stdout.strip()) < 262144:
        subprocess.run([*wsl, "sysctl", "-w", "vm.max_map_count=524288"], check=True)


def configure(refresh_scope: bool = False) -> None:
    if not ENV.exists():
        ENV.write_text(f"DB_PASSWORD={secrets.token_urlsafe(32)}\n", encoding="utf-8")
    ensure_map_limit()
    subprocess.run([*COMPOSE, "up", "-d", "sonar"], check=True)
    env = dotenv_values(ENV)
    client = requests.Session()
    client.trust_env = False
    for _ in range(120):
        try:
            if client.get(URL + "/api/system/status", timeout=4).json()["status"] == "UP":
                break
        except (requests.RequestException, KeyError):
            pass
        time.sleep(2)
    else:
        raise RuntimeError("SonarQube not ready. Check compose logs.")
    if env.get("SCAN_TOKEN") and not refresh_scope:
        print(URL)
        return

    def post(endpoint: str, **params: str | list[str]) -> requests.Response:
        response = client.post(URL + "/api/" + endpoint, data=params, timeout=30, allow_redirects=False)
        if response.status_code not in (200, 204):
            raise RuntimeError(f"{endpoint}: HTTP {response.status_code}")
        return response

    def store(name: str, value: str) -> None:
        with ENV.open("a", encoding="utf-8") as file:
            file.write(f"{name}={value}\n")

    password = env.get("ADMIN_PASSWORD")
    if not password:
        password = secrets.token_urlsafe(32) + "Aa4!"
        store("ADMIN_PASSWORD", password)
        client.auth = ("admin", "admin")
        post("users/change_password", login="admin", previousPassword="admin", password=password)
        client.cookies.clear()
    client.auth = ("admin", password)
    projects = client.get(URL + "/api/projects/search", params={"projects": PROJECT}, timeout=15)
    projects.raise_for_status()
    if not projects.json()["components"]:
        post("projects/create", project=PROJECT, name="AgentDojo Examples", visibility="private")
    for line in Path("sonar-project.properties").read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        if key in ("sonar.inclusions", "sonar.exclusions"):
            post("settings/set", component=PROJECT, key=key, values=value.split(","))
    if env.get("SCAN_TOKEN"):
        return
    name = "AgentDojo Examples"
    gates = client.get(URL + "/api/qualitygates/list", timeout=15).json()["qualitygates"]
    if not any(g["name"] == name for g in gates):
        post("qualitygates/copy", sourceName="Sonar way", name=name)
    conditions = client.get(URL + "/api/qualitygates/show", params={"name": name}, timeout=15).json()["conditions"]
    for metric, op, threshold in [
        ("test_failures", "GT", "0"),
        ("test_errors", "GT", "0"),
        ("new_branch_coverage", "LT", "70"),
    ]:
        if not any(condition["metric"] == metric for condition in conditions):
            post("qualitygates/create_condition", gateName=name, metric=metric, op=op, error=threshold)
    post("qualitygates/select", gateName=name, projectKey=PROJECT)
    token = post(
        "user_tokens/generate", name="agentdojo-local-scan", type="PROJECT_ANALYSIS_TOKEN", projectKey=PROJECT
    ).json()["token"]
    store("SCAN_TOKEN", token)
    print(URL)


def gate() -> int:
    client = requests.Session()
    client.trust_env = False
    client.auth = ("admin", dotenv_values(ENV)["ADMIN_PASSWORD"])
    response = client.get(URL + "/api/qualitygates/project_status", params={"projectKey": PROJECT}, timeout=15)
    response.raise_for_status()
    result = response.json()["projectStatus"]
    print("Quality Gate:", result["status"])
    for condition in result.get("conditions", []):
        print(condition["metricKey"], condition.get("actualValue", "-"), condition["status"])
    return int(result["status"] != "OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["start", "stop", "gate", "scope"])
    action = parser.parse_args().task
    if action in ("start", "scope"):
        configure(refresh_scope=action == "scope")
    elif action == "stop":
        subprocess.run([*COMPOSE, "stop"], check=True)
    else:
        raise SystemExit(gate())
