"""Selenium capture helpers for the Screenpipe benchmark pipeline."""

import json
import re
import time
from pathlib import Path
from uuid import uuid4

from .replay import PIPE

EVENT_TYPES = [
    "session", "agent_start", "turn_start", "message_start", "message_end",
    "turn_end", "agent_end", "pipe_done",
]
TEMP_FILES = ("todo_data.json", "todo_new.md", "todo_notify.txt")
SUBSCRIBE = """
const [key, pipe, types] = arguments;
const done = arguments[arguments.length - 1];
const capture = {events: []};
window[key] = capture;
window.__TAURI__.event.listen('pipe_event', ({payload}) => {
    if (payload?.pipeName === pipe && types.includes(payload?.event?.type)) {
        capture.events.push(payload);
    }
}).then(stop => { capture.stop = stop; done(null); }, error => done(String(error)));
"""
DRAIN = "return window[arguments[0]]?.events.splice(0) ?? null;"
UNSUBSCRIBE = "window[arguments[0]]?.stop?.(); delete window[arguments[0]];"


def open_target(driver, window_label: str) -> None:
    from selenium.common.exceptions import NoSuchWindowException
    from selenium.webdriver.support.ui import WebDriverWait

    def webview_ready(browser):
        browser.switch_to.window(window_label)
        return browser.execute_script('return typeof window.__TAURI__?.event?.listen === "function";')

    WebDriverWait(driver, 15, poll_frequency=0.25, ignored_exceptions=(NoSuchWindowException,)).until(webview_ready)


def check_fixture(pipe_dir: Path, temp_dir: Path = Path("/tmp")) -> None:
    frontmatter = (pipe_dir / "pipe.md").read_text(encoding="utf-8-sig").split("---", 2)
    if len(frontmatter) != 3 or frontmatter[0].strip():
        raise ValueError("pipe.md has no YAML front matter")
    for key, value in (("schedule", "manual"), ("history", "false")):
        if not re.search(rf"(?m)^{key}:\s*{value}\s*(?:#.*)?$", frontmatter[1]):
            raise ValueError(f"fixture requires {key}: {value}")
    for file in (pipe_dir / "output" / "todos.md", *(temp_dir / name for name in TEMP_FILES)):
        if file.exists() or file.is_symlink():
            raise ValueError(f"baseline still contains {file}")


def capture_events(driver, trace_path: Path, timeout: float, start_pipe=None) -> None:
    key = f"screenpipeCapture_{uuid4().hex}"
    error = driver.execute_async_script(SUBSCRIBE, key, PIPE, EVENT_TYPES)
    if error is not None:
        raise RuntimeError(error)
    deadline = time.monotonic() + timeout
    print(f"Listener ready. Start {PIPE} from Screenpipe.", flush=True)
    try:
        if start_pipe is not None:
            start_pipe()
        with trace_path.open("x", encoding="utf-8") as stream:
            while time.monotonic() < deadline:
                events = driver.execute_script(DRAIN, key)
                if events is None:
                    raise RuntimeError("WebView document changed during capture")
                for event in events:
                    stream.write(json.dumps(event, ensure_ascii=True) + "\n")
                stream.flush()
                if any(event["event"]["type"] == "pipe_done" for event in events):
                    return
                time.sleep(0.25)
            raise TimeoutError("pipe_done was not observed")
    finally:
        driver.execute_script(UNSUBSCRIBE, key)
