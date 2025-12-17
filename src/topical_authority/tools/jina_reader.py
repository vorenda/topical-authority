"""JinaAI Reader tool for extracting clean content from URLs"""

import httpx
from typing import Optional
from pydantic import BaseModel, Field

from ..config import get_settings
from .cache import get_cache
from ..utils.rate_limiter import get_rate_limiter_manager


class JinaSearchResult(BaseModel):
    """A single search result from JinaAI"""
    url: str = Field(..., description="Result URL")
    title: str = Field("", description="Result title")
    snippet: str = Field("", description="Result snippet/description")


class JinaContent(BaseModel):
    """Extracted content from a URL"""
    url: str = Field(..., description="Source URL")
    title: Optional[str] = Field(None, description="Page title")
    content: str = Field(..., description="Extracted markdown content")
    word_count: int = Field(0, description="Word count of content")


class JinaReaderTool:
    """Tool for extracting clean content from URLs using JinaAI Reader and Search"""

    READER_URL = "https://r.jina.ai"
    SEARCH_URL = "https://s.jina.ai"
    SOURCE_NAME = "jina"

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the JinaAI Reader tool.

        Args:
            api_key: JinaAI API key. If not provided, uses settings.
        """
        settings = get_settings()
        self.api_key = api_key or (settings.jina_api_key.get_secret_value() if settings.jina_api_key else None)
        self.cache = get_cache()
        self.rate_limiter = get_rate_limiter_manager()

    async def extract_content(self, url: str, use_cache: bool = True) -> JinaContent:
        """
        Extract clean content from a URL.

        Args:
            url: The URL to extract content from
            use_cache: Whether to use cached results

        Returns:
            JinaContent with extracted markdown
        """
        # Check cache first
        if use_cache:
            cached = self.cache.get(self.SOURCE_NAME, url)
            if cached:
                return JinaContent(**cached)

        # Rate limit
        await self.rate_limiter.acquire(self.SOURCE_NAME, rpm=60)

        # Make request
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{self.READER_URL}/{url}",
                headers=headers
            )
            response.raise_for_status()
            content = response.text

        # Parse response
        result = JinaContent(
            url=url,
            title=self._extract_title(content),
            content=content,
            word_count=len(content.split())
        )

        # Cache result
        if use_cache:
            self.cache.set(self.SOURCE_NAME, url, result.model_dump())

        return result

    @staticmethod
    def _extract_title(content: str) -> Optional[str]:
        """Extract title from markdown content (first H1)"""
        for line in content.split('\n'):
            line = line.strip()
            if line.startswith('# '):
                return line[2:].strip()
        return None

    async def extract_multiple(self, urls: list[str], use_cache: bool = True) -> list[JinaContent]:
        """
        Extract content from multiple URLs.

        Args:
            urls: List of URLs to extract
            use_cache: Whether to use cached results

        Returns:
            List of JinaContent results
        """
        import asyncio
        tasks = [self.extract_content(url, use_cache) for url in urls]
        return await asyncio.gather(*tasks, return_exceptions=True)

    async def search(self, query: str, num_results: int = 10, use_cache: bool = True) -> list[JinaSearchResult]:
        """
        Search Google via JinaAI and return URLs with titles.

        Args:
            query: Search query
            num_results: Maximum number of results to return
            use_cache: Whether to use cached results

        Returns:
            List of JinaSearchResult with url, title, snippet
        """
        import re

        cache_key = f"search:{query}:{num_results}"

        # Check cache first
        if use_cache:
            cached = self.cache.get(self.SOURCE_NAME, cache_key)
            if cached:
                return [JinaSearchResult(**r) for r in cached]

        # Rate limit
        await self.rate_limiter.acquire(self.SOURCE_NAME, rpm=60)

        # Make request with US geolocation
        headers = {
            "Accept": "application/json",
            "X-Locale": "en-US",  # Force US locale for search results
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{self.SEARCH_URL}/{query}",
                headers=headers
            )
            response.raise_for_status()

            # JinaAI returns markdown by default, JSON with Accept header
            content_type = response.headers.get("content-type", "")

            results = []
            if "application/json" in content_type:
                # JSON response
                data = response.json()
                for item in data.get("data", [])[:num_results]:
                    results.append(JinaSearchResult(
                        url=item.get("url", ""),
                        title=item.get("title", ""),
                        snippet=item.get("description", item.get("content", ""))[:500]
                    ))
            else:
                # Markdown response - parse it
                content = response.text
                # Pattern to match markdown links with titles
                # Format: [Title](URL) - Description
                pattern = r'\[([^\]]+)\]\((https?://[^\)]+)\)'
                matches = re.findall(pattern, content)

                for title, url in matches[:num_results]:
                    # Skip jina.ai internal links
                    if "jina.ai" in url:
                        continue
                    results.append(JinaSearchResult(
                        url=url,
                        title=title,
                        snippet=""
                    ))

        # Cache results
        if use_cache and results:
            self.cache.set(self.SOURCE_NAME, cache_key, [r.model_dump() for r in results])

        return results[:num_results]


# Convenience function
async def extract_url_content(url: str) -> JinaContent:
    """Extract content from a URL using JinaAI Reader"""
    tool = JinaReaderTool()
    return await tool.extract_content(url)
