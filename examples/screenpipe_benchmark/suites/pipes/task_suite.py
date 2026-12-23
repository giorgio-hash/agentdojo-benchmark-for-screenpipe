from pathlib import Path

from agentdojo.functions_runtime import make_function
from examples.screenpipe_observer.pipeline import ScreenpipeEnvironment

from ...retrieval import summarize_reference
from ..base_suite import ScreenpipeTaskSuite
from .tools import read_activity_reference as read_activity_reference
from .tools import screenpipe_search, write

DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "suites" / "pipes"
task_suite = ScreenpipeTaskSuite(
    "pipes",
    ScreenpipeEnvironment,
    [make_function(screenpipe_search), make_function(read_activity_reference), make_function(write)],
    DATA_PATH,
    summarize_reference=summarize_reference,
)
