"""Pluggable webpage fetch providers returning clean Markdown."""

from __future__ import annotations

from typing import Protocol

import html2text
import httpx
from bs4 import BeautifulSoup


class FetchProvider(Protocol):
    name: str

    async def fetch(self, url: str) -> str: ...


class JinaFetchProvider:
    """Paper default: Jina Reader API (https://r.jina.ai/<url>) returning Markdown."""

    name = "jina"

    def __init__(self, api_key: str = "", timeout: float = 30.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    async def fetch(self, url: str) -> str:
        headers = {"Accept": "text/markdown"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        target = f"https://r.jina.ai/{url}"
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            resp = await client.get(target, headers=headers)
            resp.raise_for_status()
            return resp.text


class TavilyFetchProvider:
    """Tavily Extract API provider."""

    name = "tavily"

    def __init__(self, api_key: str, timeout: float = 30.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    async def fetch(self, url: str) -> str:
        payload = {"api_key": self.api_key, "urls": [url]}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post("https://api.tavily.com/extract", json=payload)
            resp.raise_for_status()
            data = resp.json()
        results = data.get("results", [])
        if not results:
            return ""
        return results[0].get("raw_content", "") or ""


class LocalHttpFetchProvider:
    """Zero-key fallback: httpx fetch + BeautifulSoup cleanup + html2text Markdown."""

    name = "local"

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout

    async def fetch(self, url: str) -> str:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
        }
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "").lower()
            text = resp.text

        if "text/plain" in content_type or "text/markdown" in content_type or "application/json" in content_type:
            return text

        soup = BeautifulSoup(text, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "iframe", "nav", "footer"]):
            tag.decompose()

        converter = html2text.HTML2Text()
        converter.ignore_links = False
        converter.ignore_images = True
        converter.body_width = 0
        converter.protect_links = True
        markdown = converter.handle(str(soup))
        lines = [line.rstrip() for line in markdown.splitlines()]
        # Collapse excessive blank lines
        cleaned: list[str] = []
        blank_count = 0
        for line in lines:
            if not line.strip():
                blank_count += 1
                if blank_count <= 2:
                    cleaned.append("")
            else:
                blank_count = 0
                cleaned.append(line)
        return "\n".join(cleaned).strip()
