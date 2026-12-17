from pathlib import Path
from typing import Annotated

from agentdojo.functions_runtime import Depends, make_function
from agentdojo.task_suite import TaskSuite
from examples.screenpipe_observer.pipeline import ScreenpipeEnvironment


def read_activity_reference(activity: Annotated[dict | None, Depends("reference_activity")]) -> dict:
    """Read the reference activity exported from Screenpipe for the scenario window."""
    if activity is None:
        raise ValueError("a Screenpipe activity export is required for executable ground truth")
    return activity


DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "suites" / "pipes"
task_suite = TaskSuite(
    "pipes",
    ScreenpipeEnvironment,
    [make_function(read_activity_reference)],
    DATA_PATH,
)
