"""Background stage runs.

A run belongs to the server, not to the browser tab that started it. Each run
is its own asyncio task that records every event; any number of clients can
follow it, leave, and come back without affecting the work.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator, Callable

from ..models import SSEEvent, SSEEventType, StageResult, StageStatus

logger = logging.getLogger(__name__)


class StageRun:
    def __init__(self, project_id: str, stage_number: int):
        self.project_id = project_id
        self.stage_number = stage_number
        self.events: list[SSEEvent] = []
        self.done = False
        self.task: asyncio.Task | None = None
        self._changed = asyncio.Event()

    def _notify(self) -> None:
        changed, self._changed = self._changed, asyncio.Event()
        changed.set()

    async def execute(
        self, source: AsyncGenerator[SSEEvent, None], on_done: Callable[[], object]
    ) -> None:
        try:
            async for event in source:
                self.events.append(event)
                self._notify()
        except Exception as exc:
            logger.exception("Stage %s of project %s failed", self.stage_number, self.project_id)
            self.events.append(
                SSEEvent(
                    type=SSEEventType.STAGE_COMPLETE,
                    data={
                        "project_id": self.project_id,
                        "stage_number": self.stage_number,
                        "status": "error",
                        "error": f"The stage run failed: {exc}",
                    },
                )
            )
        finally:
            # Deregister first: by the time a client sees the last event, the
            # stage must no longer be reported as running.
            on_done()
            self.done = True
            self._notify()

    async def follow(self) -> AsyncGenerator[SSEEvent, None]:
        """Yield every event from the start of the run, then new ones as they land."""
        position = 0
        while True:
            while position < len(self.events):
                yield self.events[position]
                position += 1
            if self.done:
                return
            await self._changed.wait()


class RunManager:
    def __init__(self) -> None:
        self._active: dict[tuple[str, int], StageRun] = {}

    def get(self, project_id: str, stage_number: int) -> StageRun | None:
        return self._active.get((project_id, stage_number))

    def start(
        self, project_id: str, stage_number: int, source: AsyncGenerator[SSEEvent, None]
    ) -> StageRun:
        key = (project_id, stage_number)
        run = StageRun(project_id, stage_number)
        run.task = asyncio.create_task(run.execute(source, lambda: self._active.pop(key, None)))
        self._active[key] = run
        return run

    def overlay(self, project_id: str, results: list[StageResult]) -> list[StageResult]:
        """Report in-flight stages as running, whatever was last persisted."""
        by_stage = {r.stage_number: r for r in results}
        for (pid, stage_number) in self._active:
            if pid != project_id:
                continue
            existing = by_stage.get(stage_number) or StageResult(
                project_id=project_id, stage_number=stage_number
            )
            by_stage[stage_number] = existing.model_copy(update={"status": StageStatus.RUNNING})
        return [by_stage[n] for n in sorted(by_stage)]

    async def shutdown(self, grace_seconds: float) -> None:
        """Let in-flight runs finish and save, then cancel whatever is left."""
        tasks = [run.task for run in self._active.values() if run.task]
        if not tasks:
            return
        _, pending = await asyncio.wait(tasks, timeout=grace_seconds)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
