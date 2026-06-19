import asyncio
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Iterable
from typing import Any


class BackgroundDispatcher(ABC):
    @abstractmethod
    async def enqueue(self, awaitable: Awaitable[Any]) -> None:
        raise NotImplementedError

    async def enqueue_many(self, awaitables: Iterable[Awaitable[Any]]) -> None:
        for awaitable in awaitables:
            await self.enqueue(awaitable)

    async def gather(self, awaitables: Iterable[Awaitable[Any]]) -> list[Any]:
        tasks = list(awaitables)
        if not tasks:
            return []
        return list(await asyncio.gather(*tasks))

    @abstractmethod
    async def shutdown(self) -> None:
        raise NotImplementedError
