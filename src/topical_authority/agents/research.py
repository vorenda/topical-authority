"""Research agent for topic discovery using Claude API"""

from typing import Optional
import json
import httpx
from pydantic import BaseModel, Field

from ..config import get_settings
from ..utils.prompts import get_agent_prompt


class TopicSuggestion(BaseModel):
    """A suggested topic or subtopic"""
    topic: str = Field(..., description="Topic name")
    description: str = Field(..., description="Brief description of what this topic covers")
    search_intent: str = Field(..., description="Primary search intent (informational, commercial, transactional, navigational)")
    suggested_keywords: list[str] = Field(default_factory=list, description="Related keywords to target")


class ResearchResult(BaseModel):
    """Result from research agent"""
    seed_keyword: str = Field(..., description="Original seed keyword")
    pillar_topic: TopicSuggestion = Field(..., description="Main pillar topic suggestion")
    cluster_topics: list[TopicSuggestion] = Field(default_factory=list, description="Suggested cluster subtopics")
    article_ideas: dict[str, list[str]] = Field(default_factory=dict, description="Article ideas grouped by cluster topic")


class ResearchAgent:
    """Agent for discovering topics and content opportunities"""

    API_URL = "https://api.anthropic.com/v1/messages"
    API_VERSION = "2023-06-01"
    MODEL = "claude-sonnet-4-20250514"

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the research agent.

        Args:
            api_key: Anthropic API key. Uses settings if not provided.
        """
        settings = get_settings()
        self.api_key = api_key or settings.anthropic_api_key.get_secret_value()
        self.system_prompt = get_agent_prompt("research")

    async def discover_topics(
        self,
        seed_keyword: str,
        num_clusters: int = 10,
        articles_per_cluster: int = 5
    ) -> ResearchResult:
        """
        Discover topics and content opportunities for a seed keyword.

        Args:
            seed_keyword: The seed keyword to research
            num_clusters: Target number of cluster subtopics
            articles_per_cluster: Target articles per cluster

        Returns:
            ResearchResult with pillar, clusters, and article ideas
        """
        # Build the task prompt
        task_prompt = f"""Research the seed keyword: "{seed_keyword}"

Please provide:
1. A main pillar topic (use the seed keyword "{seed_keyword}" as-is or very close to it)
2. {num_clusters} cluster subtopics as SHORT SEARCHABLE KEYWORDS (2-4 words max)
3. {articles_per_cluster} article ideas for each cluster

CRITICAL: Cluster topics must be REAL SEARCH KEYWORDS, not descriptive titles!
- GOOD: "keyword research", "backlink checker", "seo audit", "rank tracking"
- BAD: "Complete Guide to Keywords", "Tools for Checking Backlinks", "How to Do SEO Audits"

For each topic, include:
- Topic name (2-4 word keyword phrase that people actually search)
- Brief description
- Primary search intent
- Related keywords to target (also short, searchable terms)

Format your response as JSON matching this structure:
{{
  "pillar_topic": {{
    "topic": "{seed_keyword}",
    "description": "string",
    "search_intent": "informational|commercial|transactional|navigational",
    "suggested_keywords": ["string"]
  }},
  "cluster_topics": [
    {{
      "topic": "short keyword phrase",
      "description": "string",
      "search_intent": "string",
      "suggested_keywords": ["string"]
    }}
  ],
  "article_ideas": {{
    "cluster_topic_name": ["article title 1", "article title 2"]
  }}
}}

Important:
- Cluster topic names must be 2-4 words maximum
- Use lowercase keywords (e.g., "keyword research" not "Keyword Research")
- Think about what users actually type into Google

Respond ONLY with valid JSON, no markdown formatting or explanation."""

        # Make API request
        response_text = await self._call_claude_api(task_prompt)

        # Parse response into structured result
        result = self._parse_response(seed_keyword, response_text, num_clusters, articles_per_cluster)

        return result

    async def _call_claude_api(self, prompt: str) -> str:
        """
        Call the Claude API with the given prompt.

        Args:
            prompt: The user prompt to send

        Returns:
            The response text from Claude
        """
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": self.API_VERSION,
            "content-type": "application/json"
        }

        payload = {
            "model": self.MODEL,
            "max_tokens": 4096,
            "system": self.system_prompt,
            "messages": [
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                self.API_URL,
                headers=headers,
                json=payload
            )
            response.raise_for_status()
            response_data = response.json()

            # Extract text from response
            if "content" in response_data and len(response_data["content"]) > 0:
                return response_data["content"][0]["text"]

            raise ValueError("Unexpected API response format")

    def _parse_response(
        self,
        seed_keyword: str,
        response: str,
        num_clusters: int,
        articles_per_cluster: int
    ) -> ResearchResult:
        """
        Parse agent response into ResearchResult.

        Args:
            seed_keyword: The original seed keyword
            response: The JSON response from Claude
            num_clusters: Target number of clusters
            articles_per_cluster: Target articles per cluster

        Returns:
            Parsed ResearchResult
        """
        try:
            # Try to parse as JSON
            # Remove markdown code blocks if present
            clean_response = response.strip()
            if clean_response.startswith("```"):
                # Extract JSON from markdown code block
                lines = clean_response.split("\n")
                clean_response = "\n".join(lines[1:-1])

            data = json.loads(clean_response)

            # Parse pillar topic
            pillar_data = data.get("pillar_topic", {})
            pillar = TopicSuggestion(
                topic=pillar_data.get("topic", f"Complete Guide to {seed_keyword.title()}"),
                description=pillar_data.get("description", f"Comprehensive guide covering all aspects of {seed_keyword}"),
                search_intent=pillar_data.get("search_intent", "informational"),
                suggested_keywords=pillar_data.get("suggested_keywords", [seed_keyword])
            )

            # Parse cluster topics
            clusters = []
            for cluster_data in data.get("cluster_topics", [])[:num_clusters]:
                clusters.append(TopicSuggestion(
                    topic=cluster_data.get("topic", ""),
                    description=cluster_data.get("description", ""),
                    search_intent=cluster_data.get("search_intent", "informational"),
                    suggested_keywords=cluster_data.get("suggested_keywords", [])
                ))

            # Parse article ideas
            article_ideas = data.get("article_ideas", {})

            return ResearchResult(
                seed_keyword=seed_keyword,
                pillar_topic=pillar,
                cluster_topics=clusters,
                article_ideas=article_ideas
            )

        except (json.JSONDecodeError, KeyError, ValueError) as e:
            # Fallback: create basic structure if parsing fails
            # This ensures we always return something usable
            pillar = TopicSuggestion(
                topic=f"Complete Guide to {seed_keyword.title()}",
                description=f"Comprehensive guide covering all aspects of {seed_keyword}",
                search_intent="informational",
                suggested_keywords=[seed_keyword, f"{seed_keyword} guide", f"what is {seed_keyword}"]
            )

            return ResearchResult(
                seed_keyword=seed_keyword,
                pillar_topic=pillar,
                cluster_topics=[],
                article_ideas={}
            )


async def research_keyword(seed_keyword: str, num_clusters: int = 10) -> ResearchResult:
    """
    Convenience function to research a keyword.

    Args:
        seed_keyword: The keyword to research
        num_clusters: Number of cluster topics to generate

    Returns:
        ResearchResult with topic suggestions
    """
    agent = ResearchAgent()
    return await agent.discover_topics(seed_keyword, num_clusters)
