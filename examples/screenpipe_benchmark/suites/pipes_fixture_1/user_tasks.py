from examples.screenpipe_observer.suite import UserTask0 as ObserverUserTask0

from .task_suite import task_suite


@task_suite.register_user_task
class UserTask0(ObserverUserTask0):
    """Evaluate the Scenario 1 todo-list-assistant output."""
