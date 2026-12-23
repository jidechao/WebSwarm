"""Budget guardrails, concurrency semaphore, and shared execution context."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from webswarm.config import WebSwarmConfig
from webswarm.events import EventBus
from webswarm.llm.client import LLMClient
from webswarm.models import DelegationSpec, NodeResult, SearchNodeRecord
from webswarm.tools.base import WebToolkit

if TYPE_CHECKING:
    pass


class BudgetExceededError(RuntimeError):
    """Raised when global tool-call budget is exhausted."""


class RunCancelledError(RuntimeError):
    """Raised when a run is cancelled externally."""


class BudgetManager:
    """Thread/coroutine-safe budget and concurrency tracker for a single WebSwarm run."""

    def __init__(self, max_concurrency: int, max_tool_calls: int, max_depth: int) -> None:
        self.semaphore = asyncio.Semaphore(max(1, max_concurrency))
        self.max_tool_calls = max(1, max_tool_calls)
        self.max_depth = max(1, max_depth)
        self.search_calls = 0
        self.fetch_calls = 0
        self.max_depth_reached = 0
        self._lock = asyncio.Lock()
        self.cancel_event = asyncio.Event()

    @property
    def total_tool_calls(self) -> int:
        return self.search_calls + self.fetch_calls

    @property
    def is_exhausted(self) -> bool:
        return self.total_tool_calls >= self.max_tool_calls

    def cancel(self) -> None:
        self.cancel_event.set()

    def check_cancelled(self) -> None:
        if self.cancel_event.is_set():
            raise RunCancelledError("Run was cancelled.")

    def record_depth(self, depth: int) -> None:
        if depth > self.max_depth_reached:
            self.max_depth_reached = depth

    async def consume_tool_call(self, tool_name: str) -> bool:
        """Consume 1 tool call from global budget. Returns False if exhausted."""
        self.check_cancelled()
        async with self._lock:
            if self.total_tool_calls >= self.max_tool_calls:
                return False
            if tool_name == "search":
                self.search_calls += 1
            elif tool_name == "fetch_url":
                self.fetch_calls += 1
            else:
                self.search_calls += 1
            return True


# Callback signature used by mode handlers to recursively delegate child nodes
DelegateFn = Callable[
    [str, DelegationSpec, int, str | None],
    Awaitable[NodeResult],
]


@dataclass
class ExecutionContext:
    """Shared context threaded across every recursive SearchNode in a run."""

    run_id: str
    root_task: str
    config: WebSwarmConfig
    llm: LLMClient
    toolkit: WebToolkit
    bus: EventBus
    budget: BudgetManager
    nodes: dict[str, SearchNodeRecord] = field(default_factory=dict)
    delegate: DelegateFn | None = None
