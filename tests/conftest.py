"""Shared deterministic Mock LLM and Mock WebToolkit fixtures for WebSwarm tests."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from webswarm.llm.client import LLMResponse
from webswarm.tools.base import WebToolkit
from webswarm.tools.search_providers import SearchResult


class FakeLLMClient:
    """Scripted async LLM client matching LLMClient.complete() interface."""

    def __init__(self, handler: Callable[[str, list[dict[str, Any]], list[dict[str, Any]] | None], LLMResponse]) -> None:
        self._handler = handler
        self.calls: list[dict[str, Any]] = []
        self.total_calls: int = 0
        self.total_prompt_tokens: int = 0
        self.total_completion_tokens: int = 0

    async def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        role: str = "atom",
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResponse:
        self.calls.append({"role": role, "messages": messages, "tools": tools})
        resp = self._handler(role, messages, tools)
        self.total_calls += 1
        self.total_prompt_tokens += resp.prompt_tokens or 10
        self.total_completion_tokens += resp.completion_tokens or 10
        return resp

    async def close(self) -> None:
        return None


class FakeSearchProvider:
    name = "fake_search"

    def __init__(self, mapping: dict[str, list[SearchResult]] | None = None) -> None:
        self.mapping = mapping or {}
        self.queries: list[tuple[str, str | None]] = []

    async def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        date_range: str | None = None,
    ) -> list[SearchResult]:
        self.queries.append((query, date_range))
        for key, res in self.mapping.items():
            if key.lower() in query.lower():
                return res[:top_k]
        return [
            SearchResult(
                title=f"Result for {query}",
                url=f"https://example.org/search?q={query.replace(' ', '_')}",
                snippet=f"Authoritative evidence matching {query}",
            )
        ]


class FakeFetchProvider:
    name = "fake_fetch"

    def __init__(self, pages: dict[str, str] | None = None) -> None:
        self.pages = pages or {}
        self.urls: list[str] = []

    async def fetch(self, url: str) -> str:
        self.urls.append(url)
        return self.pages.get(url, f"# Page Content for {url}\nFact: verified data for {url}")


def make_fake_toolkit(
    search_map: dict[str, list[SearchResult]] | None = None,
    pages: dict[str, str] | None = None,
    llm: Any = None,
) -> WebToolkit:
    return WebToolkit(
        search_provider=FakeSearchProvider(search_map),
        fetch_provider=FakeFetchProvider(pages),
        llm=llm,
        summarize_fetched_pages=llm is not None,
    )
