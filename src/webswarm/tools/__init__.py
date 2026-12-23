"""Pluggable web search and page-browsing tools for WebSwarm."""

from webswarm.tools.base import SearchResult, WebToolkit, build_web_toolkit
from webswarm.tools.fetch_providers import (
    FetchProvider,
    JinaFetchProvider,
    LocalHttpFetchProvider,
    TavilyFetchProvider,
)
from webswarm.tools.search_providers import (
    DuckDuckGoSearchProvider,
    SearchProvider,
    SerperSearchProvider,
    TavilySearchProvider,
)

__all__ = [
    "DuckDuckGoSearchProvider",
    "FetchProvider",
    "JinaFetchProvider",
    "LocalHttpFetchProvider",
    "SearchProvider",
    "SearchResult",
    "SerperSearchProvider",
    "TavilyFetchProvider",
    "TavilySearchProvider",
    "WebToolkit",
    "build_web_toolkit",
]
