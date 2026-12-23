"""Pluggable search providers aligned with WebSwarm Figure 11 schema."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from bs4 import BeautifulSoup


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str = ""
    date: str = ""


class SearchProvider(Protocol):
    name: str

    async def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        date_range: str | None = None,
    ) -> list[SearchResult]: ...


_TAVILY_TIME_MAP = {
    "qdr:h": "day",
    "qdr:d": "day",
    "qdr:w": "week",
    "qdr:m": "month",
    "qdr:y": "year",
}

_DDG_TIME_MAP = {
    "qdr:h": "d",
    "qdr:d": "d",
    "qdr:w": "w",
    "qdr:m": "m",
    "qdr:y": "y",
}


class SerperSearchProvider:
    """Paper default: Serper API (https://serper.dev/), returning top-5 organic results."""

    name = "serper"

    def __init__(self, api_key: str, timeout: float = 30.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    async def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        date_range: str | None = None,
    ) -> list[SearchResult]:
        payload: dict[str, object] = {"q": query, "num": top_k}
        if date_range:
            payload["tbs"] = date_range
        headers = {
            "X-API-KEY": self.api_key,
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post("https://google.serper.dev/search", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        results: list[SearchResult] = []
        for item in data.get("organic", [])[:top_k]:
            results.append(
                SearchResult(
                    title=item.get("title", ""),
                    url=item.get("link", ""),
                    snippet=item.get("snippet", ""),
                    date=item.get("date", ""),
                )
            )
        return results


class TavilySearchProvider:
    """Tavily Search API provider."""

    name = "tavily"

    def __init__(self, api_key: str, timeout: float = 30.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    async def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        date_range: str | None = None,
    ) -> list[SearchResult]:
        payload: dict[str, object] = {
            "api_key": self.api_key,
            "query": query,
            "max_results": top_k,
            "search_depth": "basic",
        }
        if date_range and date_range in _TAVILY_TIME_MAP:
            payload["time_range"] = _TAVILY_TIME_MAP[date_range]
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post("https://api.tavily.com/search", json=payload)
            resp.raise_for_status()
            data = resp.json()

        results: list[SearchResult] = []
        for item in data.get("results", [])[:top_k]:
            results.append(
                SearchResult(
                    title=item.get("title", ""),
                    url=item.get("url", ""),
                    snippet=item.get("content", ""),
                    date=item.get("published_date", "") or "",
                )
            )
        return results


class DuckDuckGoSearchProvider:
    """Zero-key fallback search provider using duckduckgo_search + HTML Lite fallback."""

    name = "duckduckgo"

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    async def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        date_range: str | None = None,
    ) -> list[SearchResult]:
        timelimit = _DDG_TIME_MAP.get(date_range or "")
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._search_ddgs_sync, query, top_k, timelimit),
                timeout=self.timeout,
            )
        except Exception:
            return await self._search_html_fallback(query, top_k, timelimit)

    @staticmethod
    def _search_ddgs_sync(query: str, top_k: int, timelimit: str | None) -> list[SearchResult]:
        try:
            from ddgs import DDGS  # type: ignore[import-not-found]
        except ImportError:
            from duckduckgo_search import DDGS  # type: ignore[import-not-found]

        with DDGS() as ddgs:
            raw = list(ddgs.text(query, max_results=top_k, timelimit=timelimit))
        return [
            SearchResult(
                title=item.get("title", ""),
                url=item.get("href", item.get("link", "")),
                snippet=item.get("body", item.get("snippet", "")),
                date=item.get("date", ""),
            )
            for item in raw[:top_k]
        ]

    async def _search_html_fallback(
        self,
        query: str,
        top_k: int,
        timelimit: str | None,
    ) -> list[SearchResult]:
        params: dict[str, str] = {"q": query}
        if timelimit:
            params["df"] = timelimit
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            )
        }
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            resp = await client.post("https://html.duckduckgo.com/html/", data=params, headers=headers)
            resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        results: list[SearchResult] = []
        for div in soup.select(".result"):
            a = div.select_one("a.result__a")
            if not a:
                continue
            href = str(a.get("href", ""))
            if "uddg=" in href:
                qs = parse_qs(urlparse(href).query)
                if "uddg" in qs:
                    href = unquote(qs["uddg"][0])
            snippet_el = div.select_one(".result__snippet")
            results.append(
                SearchResult(
                    title=a.get_text(" ", strip=True),
                    url=href,
                    snippet=snippet_el.get_text(" ", strip=True) if snippet_el else "",
                )
            )
            if len(results) >= top_k:
                break
        return results
