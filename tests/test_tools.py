"""Tests for pluggable search/fetch providers and LLM goal-conditioned page summarization."""

from __future__ import annotations

import httpx
import pytest
import respx

from tests.conftest import FakeFetchProvider, FakeLLMClient, FakeSearchProvider
from webswarm.llm.client import LLMResponse
from webswarm.tools.base import WebToolkit
from webswarm.tools.fetch_providers import JinaFetchProvider, LocalHttpFetchProvider
from webswarm.tools.search_providers import SerperSearchProvider, TavilySearchProvider


@pytest.mark.asyncio
@respx.mock
async def test_serper_search_provider_maps_date_range() -> None:
    route = respx.post("https://google.serper.dev/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "organic": [
                    {
                        "title": "Amr Zaki - Transfermarkt",
                        "link": "https://transfermarkt.com/amr-zaki",
                        "snippet": "Transfer history of Amr Zaki",
                        "date": "2024-01-01",
                    }
                ]
            },
        )
    )
    provider = SerperSearchProvider(api_key="test-key")
    results = await provider.search("Amr Zaki transfers", top_k=5, date_range="qdr:y")
    assert route.called
    req_json = route.calls[0].request.content.decode("utf-8")
    assert '"tbs":"qdr:y"' in req_json or '"tbs": "qdr:y"' in req_json
    assert len(results) == 1
    assert results[0].title == "Amr Zaki - Transfermarkt"


@pytest.mark.asyncio
@respx.mock
async def test_tavily_search_provider_maps_date_range() -> None:
    route = respx.post("https://api.tavily.com/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Taylor Swift Tours",
                        "url": "https://en.wikipedia.org/wiki/The_Eras_Tour",
                        "content": "Concert dates list",
                    }
                ]
            },
        )
    )
    provider = TavilySearchProvider(api_key="tvly-test")
    results = await provider.search("Taylor Swift tours", top_k=5, date_range="qdr:m")
    assert route.called
    assert '"time_range":"month"' in route.calls[0].request.content.decode("utf-8") or '"time_range": "month"' in route.calls[0].request.content.decode("utf-8")
    assert len(results) == 1


@pytest.mark.asyncio
@respx.mock
async def test_jina_and_local_fetch_providers() -> None:
    respx.get("https://r.jina.ai/https://example.org/tour").mock(
        return_value=httpx.Response(200, text="# The Eras Tour\n| Date | City |\n|---|---|\n| 2023 | Glendale |")
    )
    jina = JinaFetchProvider(api_key="jina-test")
    md = await jina.fetch("https://example.org/tour")
    assert "The Eras Tour" in md

    respx.get("https://example.org/page").mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text="<html><body><script>evil()</script><h1>Ford Vehicles</h1><p>Focus Electric 2012</p></body></html>",
        )
    )
    local = LocalHttpFetchProvider()
    local_md = await local.fetch("https://example.org/page")
    assert "Ford Vehicles" in local_md
    assert "evil()" not in local_md


@pytest.mark.asyncio
async def test_toolkit_goal_conditioned_summary_invokes_summarizer_role() -> None:
    long_page = "# Huge Page\n" + ("Noise paragraph about unrelated topics.\n" * 120) + "\nTarget Fact: MSRP $39,200."
    roles_seen: list[str] = []

    def _handler(role, messages, tools):
        roles_seen.append(role)
        return LLMResponse(content="Extracted Fact: MSRP is $39,200.")

    llm = FakeLLMClient(_handler)
    toolkit = WebToolkit(
        search_provider=FakeSearchProvider(),
        fetch_provider=FakeFetchProvider({"https://example.org/ford": long_page}),
        llm=llm,
        summarize_fetched_pages=True,
    )
    out, urls, _ = await toolkit.fetch_url("https://example.org/ford", goal="Extract launch MSRP")
    assert "MSRP is $39,200" in out
    assert urls == ["https://example.org/ford"]
    assert roles_seen == ["summarizer"]
