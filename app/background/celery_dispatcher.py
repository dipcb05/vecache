from collections.abc import Awaitable
from typing import Any

from app.background.inline import InlineDispatcher


class CeleryDispatcher(InlineDispatcher):
    """Celery-aware dispatcher placeholder.

    Hot-path writes stay awaitable and async in the API process. Durable Celery
    task submission is exposed through task modules so worker adoption can be
    enabled without moving read-path logic into Celery.
    """

    async def enqueue(self, awaitable: Awaitable[Any]) -> None:
        await super().enqueue(awaitable)
