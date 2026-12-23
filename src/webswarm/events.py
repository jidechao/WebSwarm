"""Async event bus for streaming live WebSwarm execution events."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from webswarm.models import TraceEvent

EventListener = Callable[[TraceEvent], Awaitable[None] | None]


class EventBus:
    """In-process pub/sub bus supporting synchronous/async callbacks and SSE queues."""

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self._listeners: list[EventListener] = []
        self._queues: set[asyncio.Queue[TraceEvent | None]] = set()
        self._history: list[TraceEvent] = []
        self._closed = False

    def add_listener(self, listener: EventListener) -> None:
        self._listeners.append(listener)

    async def emit(
        self,
        event_type: str,
        payload: dict[str, Any] | None = None,
        *,
        node_id: str | None = None,
        parent_id: str | None = None,
    ) -> TraceEvent:
        event = TraceEvent(
            run_id=self.run_id,
            type=event_type,
            node_id=node_id,
            parent_id=parent_id,
            payload=payload or {},
        )
        self._history.append(event)

        for listener in list(self._listeners):
            res = listener(event)
            if asyncio.iscoroutine(res):
                await res

        for q in list(self._queues):
            await q.put(event)
        return event

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for q in list(self._queues):
            await q.put(None)

    async def subscribe(self, replay_history: bool = True) -> AsyncIterator[TraceEvent]:
        q: asyncio.Queue[TraceEvent | None] = asyncio.Queue()
        if replay_history:
            for ev in list(self._history):
                await q.put(ev)
        if self._closed:
            await q.put(None)
        else:
            self._queues.add(q)
        try:
            while True:
                item = await q.get()
                if item is None:
                    break
                yield item
        finally:
            self._queues.discard(q)
