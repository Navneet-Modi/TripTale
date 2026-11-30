"""Background job runner interface backed by FastAPI BackgroundTasks in v1."""

from collections.abc import Callable
from typing import Any, Protocol

from fastapi import BackgroundTasks


class JobRunner(Protocol):
    """Swappable async job enqueue protocol (BackgroundTasks now, ARQ/Celery later)."""

    def enqueue(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        """Schedule a callable for background execution."""


class FastAPIJobRunner:
    """JobRunner adapter delegating to FastAPI BackgroundTasks."""

    def __init__(self, background_tasks: BackgroundTasks) -> None:
        self._tasks = background_tasks

    def enqueue(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        self._tasks.add_task(fn, *args, **kwargs)


def get_job_runner(background_tasks: BackgroundTasks) -> JobRunner:
    """FastAPI dependency returning a JobRunner for the current request."""
    return FastAPIJobRunner(background_tasks)
