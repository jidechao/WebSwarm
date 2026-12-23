"""Unified WebToolkit exposing paper Figure 11 tool schemas & goal-conditioned page summarization."""

from __future__ import annotations

import time
from typing import Any

from webswarm.config import WebToolsConfig
from webswarm.llm.client import LLMClient
from webswarm.prompts.templates import PAGE_SUMMARIZER_PROMPT
from webswarm.tools.fetch_providers import (
    FetchProvider,
    JinaFetchProvider,
    LocalHttpFetchProvider,
    TavilyFetchProvider,
)
from webswarm.tools.search_providers import (
    DuckDuckGoSearchProvider,
    SearchProvider,
    SearchResult,
    SerperSearchProvider,
    TavilySearchProvider,
)

# Exact OpenAI tool definitions matching WebSwarm Paper Figure 11
WEB_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search",
            "description": (
                "Search for relevant information on the web with a single query. "
                "Important note: Choose query language based on information source type."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "A single search query string. Language selection guide: choose the language "
                            "that can obtain the most relevant results from the primary information sources."
                        ),
                    },
                    "date_range": {
                        "type": "string",
                        "description": "Time range (optional), default any time.",
                        "enum": ["qdr:h", "qdr:d", "qdr:w", "qdr:m", "qdr:y"],
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": (
                "Fetch content from a single URL, and extract the content you want by an intelligent agent."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "A single URL to fetch.",
                    },
                    "goal": {
                        "type": "string",
                        "description": "The goal of the content you want to extract from the web page.",
                    },
                },
                "required": ["url", "goal"],
            },
        },
    },
]


def _truncate_head_tail(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    head_len = int(max_chars * 0.8)
    tail_len = max_chars - head_len
    return (
        text[:head_len]
        + f"\n\n[... truncated {len(text) - max_chars} characters ...]\n\n"
        + text[-tail_len:]
    )


class WebToolkit:
    """Executes `search` and `fetch_url` with goal-conditioned LLM summarization."""

    def __init__(
        self,
        search_provider: SearchProvider,
        fetch_provider: FetchProvider,
        llm: LLMClient | None = None,
        *,
        top_k: int = 5,
        max_page_chars: int = 32_000,
        summarize_fetched_pages: bool = True,
    ) -> None:
        self.search_provider = search_provider
        self.fetch_provider = fetch_provider
        self.llm = llm
        self.top_k = top_k
        self.max_page_chars = max_page_chars
        self.summarize_fetched_pages = summarize_fetched_pages
        self._search_cache: dict[tuple[str, str | None], tuple[str, list[str]]] = {}
        self._raw_fetch_cache: dict[str, str] = {}

    @property
    def schemas(self) -> list[dict[str, Any]]:
        return WEB_TOOL_SCHEMAS

    async def search(self, query: str, date_range: str | None = None) -> tuple[str, list[str], int]:
        cache_key = (query.strip().lower(), date_range)
        if cache_key in self._search_cache:
            cached_out, cached_urls = self._search_cache[cache_key]
            return cached_out, list(cached_urls), 0

        t0 = time.perf_counter()
        try:
            results: list[SearchResult] = await self.search_provider.search(
                query, top_k=self.top_k, date_range=date_range
            )
        except Exception as exc:
            dur = int((time.perf_counter() - t0) * 1000)
            return f"[search error] {exc}", [], dur

        dur = int((time.perf_counter() - t0) * 1000)
        if not results:
            out = f"No search results found for query: {query}"
            self._search_cache[cache_key] = (out, [])
            return out, [], dur

        lines = [f"Search results for: {query}"]
        urls: list[str] = []
        for idx, item in enumerate(results, 1):
            urls.append(item.url)
            date_str = f" ({item.date})" if item.date else ""
            lines.append(f"{idx}. **{item.title}**{date_str}\n   URL: {item.url}\n   Snippet: {item.snippet}")
        out = "\n".join(lines)
        self._search_cache[cache_key] = (out, urls)
        return out, urls, dur

    async def fetch_url(self, url: str, goal: str) -> tuple[str, list[str], int]:
        t0 = time.perf_counter()
        if url in self._raw_fetch_cache:
            raw_content = self._raw_fetch_cache[url]
        else:
            try:
                raw_content = await self.fetch_provider.fetch(url)
            except Exception as exc:
                dur = int((time.perf_counter() - t0) * 1000)
                return f"[fetch_url error for {url}] {exc}", [], dur
            self._raw_fetch_cache[url] = raw_content

        if not raw_content.strip():
            dur = int((time.perf_counter() - t0) * 1000)
            return f"[fetch_url empty] No readable content extracted from {url}", [url], dur

        bounded = _truncate_head_tail(raw_content, self.max_page_chars)

        if self.summarize_fetched_pages and self.llm is not None and len(bounded) > 4500:
            try:
                summary_resp = await self.llm.complete(
                    [
                        {"role": "system", "content": PAGE_SUMMARIZER_PROMPT},
                        {
                            "role": "user",
                            "content": (
                                f"URL: {url}\n"
                                f"Extraction Goal: {goal}\n\n"
                                f"--- WEBPAGE CONTENT ---\n{bounded}"
                            ),
                        },
                    ],
                    role="summarizer",
                    temperature=0.2,
                )
                extracted = summary_resp.content.strip() or bounded[:6000]
            except Exception:
                extracted = bounded[:8000]
        else:
            extracted = bounded[:8000]

        dur = int((time.perf_counter() - t0) * 1000)
        return f"Source URL: {url}\n\n{extracted}", [url], dur


def build_web_toolkit(config: WebToolsConfig, llm: LLMClient | None = None) -> WebToolkit:
    s_name = config.resolved_search_provider()
    if s_name == "serper":
        search_provider: SearchProvider = SerperSearchProvider(
            api_key=config.serper_api_key, timeout=config.request_timeout_seconds
        )
    elif s_name == "tavily":
        search_provider = TavilySearchProvider(
            api_key=config.tavily_api_key, timeout=config.request_timeout_seconds
        )
    else:
        search_provider = DuckDuckGoSearchProvider(timeout=config.request_timeout_seconds)

    f_name = config.resolved_fetch_provider()
    if f_name == "jina":
        fetch_provider: FetchProvider = JinaFetchProvider(
            api_key=config.jina_api_key, timeout=config.request_timeout_seconds
        )
    elif f_name == "tavily":
        fetch_provider = TavilyFetchProvider(
            api_key=config.tavily_api_key, timeout=config.request_timeout_seconds
        )
    else:
        fetch_provider = LocalHttpFetchProvider(timeout=config.request_timeout_seconds)

    return WebToolkit(
        search_provider=search_provider,
        fetch_provider=fetch_provider,
        llm=llm,
        top_k=config.search_top_k,
        max_page_chars=config.max_page_chars,
        summarize_fetched_pages=config.summarize_fetched_pages,
    )
