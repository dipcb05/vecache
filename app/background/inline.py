import asyncio
from collections.abc import Awaitable
from typing import Any

from app.background.base import BackgroundDispatcher


class InlineDispatcher(BackgroundDispatcher):
    def __init__(self, failure_mode: str = "ignore") -> None:
        self.failure_mode = failure_mode
        self.tasks: set[asyncio.Task[Any]] = set()

    async def enqueue(self, awaitable: Awaitable[Any]) -> None:
        task = asyncio.create_task(self._run(awaitable))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def shutdown(self) -> None:
        if not self.tasks:
            return
        await asyncio.gather(*self.tasks, return_exceptions=self.failure_mode == "ignore")

    async def _run(self, awaitable: Awaitable[Any]) -> None:
        try:
            await awaitable
        except Exception:
            if self.failure_mode == "strict":
                raise
