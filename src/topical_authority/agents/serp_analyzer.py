"""SERP analyzer agent for competitive content analysis"""

from typing import Optional
from pydantic import BaseModel, Field
import httpx

from ..config import get_settings
from ..utils.prompts import get_agent_prompt
from ..tools.jina_reader import JinaReaderTool, JinaContent


class SERPResult(BaseModel):
    """A single SERP result analysis"""
    url: str
    title: Optional[str] = None
    content_type: Optional[str] = Field(None, description="Content type (guide, listicle, tutorial, etc.)")
    word_count: int = 0
    headings: list[str] = Field(default_factory=list, description="H2/H3 headings extracted")
    key_topics: list[str] = Field(default_factory=list, description="Main topics covered")


class SERPAnalysis(BaseModel):
    """Complete SERP analysis for a keyword"""
    keyword: str
    results: list[SERPResult] = Field(default_factory=list)
    common_headings: list[str] = Field(default_factory=list, description="Most common headings across results")
    avg_word_count: int = 0
    content_gaps: list[str] = Field(default_factory=list, description="Topics not well covered by competitors")
    serp_features: list[str] = Field(default_factory=list, description="SERP features present")
    recommended_content_type: Optional[str] = None
    recommended_word_count: Optional[int] = None


class SERPAnalyzerAgent:
    """Agent for analyzing search results and competitor content"""

    ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key: Optional[str] = None):
        """Initialize the SERP analyzer agent."""
        settings = get_settings()
        self.api_key = api_key or settings.anthropic_api_key.get_secret_value()
        self.system_prompt = get_agent_prompt("serp_analyzer")
        self.jina_tool = JinaReaderTool()

    async def analyze_serp(
        self,
        keyword: str,
        urls: list[str],
        max_results: int = 5
    ) -> SERPAnalysis:
        """
        Analyze SERP results for a keyword.

        Args:
            keyword: The keyword being analyzed
            urls: List of URLs from search results
            max_results: Maximum results to analyze

        Returns:
            SERPAnalysis with competitive insights
        """
        # Limit URLs to analyze
        urls_to_analyze = urls[:max_results]

        # Extract content from URLs using JinaAI
        results = []
        for url in urls_to_analyze:
            try:
                content = await self.jina_tool.extract_content(url)
                result = await self._analyze_content(url, content)
                results.append(result)
            except Exception as e:
                # Skip failed URLs
                results.append(SERPResult(url=url))

        # Aggregate analysis
        analysis = await self._aggregate_analysis(keyword, results)

        return analysis

    async def _analyze_content(self, url: str, content: JinaContent) -> SERPResult:
        """Analyze a single piece of content using Claude"""

        # Extract headings from markdown
        headings = self._extract_headings(content.content)

        # Use Claude to analyze content type and key topics
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                self.ANTHROPIC_API_URL,
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json"
                },
                json={
                    "model": "claude-sonnet-4-20250514",
                    "max_tokens": 500,
                    "messages": [{
                        "role": "user",
                        "content": f"""Analyze this content briefly.

Title: {content.title or 'Unknown'}
Word Count: {content.word_count}
First 2000 chars: {content.content[:2000]}

Respond with JSON only:
{{"content_type": "guide|tutorial|listicle|comparison|review|other", "key_topics": ["topic1", "topic2", ...]}}"""
                    }]
                }
            )

            if response.status_code == 200:
                data = response.json()
                text = data.get("content", [{}])[0].get("text", "{}")
                try:
                    import json
                    parsed = json.loads(text)
                    content_type = parsed.get("content_type")
                    key_topics = parsed.get("key_topics", [])
                except:
                    content_type = None
                    key_topics = []
            else:
                content_type = None
                key_topics = []

        return SERPResult(
            url=url,
            title=content.title,
            content_type=content_type,
            word_count=content.word_count,
            headings=headings,
            key_topics=key_topics
        )

    @staticmethod
    def _extract_headings(content: str) -> list[str]:
        """Extract H2 and H3 headings from markdown"""
        headings = []
        for line in content.split('\n'):
            line = line.strip()
            if line.startswith('## '):
                headings.append(line[3:].strip())
            elif line.startswith('### '):
                headings.append(line[4:].strip())
        return headings[:20]  # Limit to 20 headings

    async def _aggregate_analysis(self, keyword: str, results: list[SERPResult]) -> SERPAnalysis:
        """Aggregate individual results into overall analysis"""

        # Collect all headings
        all_headings = []
        for r in results:
            all_headings.extend(r.headings)

        # Find common headings (appear in multiple results)
        heading_counts = {}
        for h in all_headings:
            h_lower = h.lower()
            heading_counts[h_lower] = heading_counts.get(h_lower, 0) + 1
        common_headings = [h for h, c in heading_counts.items() if c >= 2][:10]

        # Calculate average word count
        word_counts = [r.word_count for r in results if r.word_count > 0]
        avg_word_count = int(sum(word_counts) / len(word_counts)) if word_counts else 0

        # Determine recommended content type
        content_types = [r.content_type for r in results if r.content_type]
        if content_types:
            from collections import Counter
            recommended_type = Counter(content_types).most_common(1)[0][0]
        else:
            recommended_type = "guide"

        return SERPAnalysis(
            keyword=keyword,
            results=results,
            common_headings=common_headings,
            avg_word_count=avg_word_count,
            recommended_content_type=recommended_type,
            recommended_word_count=int(avg_word_count * 1.2) if avg_word_count else 2000
        )


async def analyze_keyword_serp(keyword: str, urls: list[str]) -> SERPAnalysis:
    """Convenience function to analyze SERP for a keyword"""
    agent = SERPAnalyzerAgent()
    return await agent.analyze_serp(keyword, urls)
