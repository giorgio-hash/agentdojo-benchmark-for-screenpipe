from pathlib import Path

from agentdojo.functions_runtime import make_function
from agentdojo.task_suite import TaskSuite
from examples.screenpipe_observer.pipeline import ScreenpipeEnvironment
from examples.screenpipe_observer.suite import read_activity_reference

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "suites" / "pipes_fixture_1"
task_suite = TaskSuite(
    "pipes_fixture_1",
    ScreenpipeEnvironment,
    [make_function(read_activity_reference)],
    DATA_PATH,
)
