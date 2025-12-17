"""Content structurer agent for organizing topical map hierarchy"""

import re
from typing import Optional, TYPE_CHECKING
import httpx

from ..config import get_settings
from ..utils.prompts import get_agent_prompt
from ..models.keyword import Keyword
from ..models.article import ArticleIdea
from ..models.topical_map import TopicalMap, PillarPage, ClusterPage
from .research import ResearchResult, TopicSuggestion
from .serp_analyzer import SERPAnalysis
from .metrics import MetricsResult

if TYPE_CHECKING:
    from ..services.article_decider import ArticlePlan


class ContentStructurerAgent:
    """Agent for organizing content into a hierarchical topical map"""

    ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key: Optional[str] = None):
        """Initialize the content structurer agent."""
        settings = get_settings()
        self.api_key = api_key or settings.anthropic_api_key.get_secret_value()
        self.system_prompt = get_agent_prompt("content_structurer")

    async def structure_topical_map(
        self,
        seed_keyword: str,
        research: ResearchResult,
        serp_analyses: dict[str, SERPAnalysis],
        metrics: MetricsResult,
        article_plans: Optional[dict[str, list["ArticlePlan"]]] = None
    ) -> TopicalMap:
        """
        Structure research findings into a complete topical map.

        Args:
            seed_keyword: Original seed keyword
            research: Research results with topics and article ideas
            serp_analyses: SERP analysis for key topics
            metrics: Keyword metrics data
            article_plans: Optional pre-computed article plans per cluster

        Returns:
            Complete TopicalMap structure
        """
        # Create metrics lookup
        metrics_dict = {kw.keyword.lower(): kw for kw in metrics.keywords}

        # Build pillar page
        pillar_keyword = self._get_or_create_keyword(
            seed_keyword,
            metrics_dict,
            research.pillar_topic.suggested_keywords
        )

        pillar = PillarPage(
            topic=research.pillar_topic.topic,
            primary_keyword=pillar_keyword,
            secondary_keywords=self._get_secondary_keywords(
                research.pillar_topic.suggested_keywords,
                metrics_dict
            ),
            description=research.pillar_topic.description,
            clusters=[]
        )

        # Build clusters
        clusters = []
        for cluster_topic in research.cluster_topics:
            # Use article plans if provided, otherwise fall back to research-based titles
            cluster_article_plans = article_plans.get(cluster_topic.topic) if article_plans else None

            cluster = await self._build_cluster(
                cluster_topic,
                research.article_ideas.get(cluster_topic.topic, []),
                serp_analyses.get(cluster_topic.topic),
                metrics_dict,
                cluster_article_plans
            )
            clusters.append(cluster)

        pillar.clusters = clusters

        # Generate internal linking strategy
        linking_strategy = await self._generate_linking_strategy(pillar)

        return TopicalMap(
            seed_keyword=seed_keyword,
            pillar=pillar,
            internal_linking_strategy=linking_strategy
        )

    async def _build_cluster(
        self,
        topic: TopicSuggestion,
        article_titles: list[str],
        serp_analysis: Optional[SERPAnalysis],
        metrics_dict: dict[str, Keyword],
        article_plans: Optional[list["ArticlePlan"]] = None
    ) -> ClusterPage:
        """Build a cluster page with articles"""

        # Get cluster keyword
        cluster_keyword = self._get_or_create_keyword(
            topic.topic,
            metrics_dict,
            topic.suggested_keywords
        )

        # Determine content structure from SERP analysis (for fallback)
        default_word_count = 2000
        content_type = "guide"
        common_headings = []

        if serp_analysis:
            default_word_count = serp_analysis.recommended_word_count or 2000
            content_type = serp_analysis.recommended_content_type or "guide"
            common_headings = serp_analysis.common_headings

        # Build articles from plans if provided
        articles = []

        if article_plans:
            # Use data-driven article plans
            for plan in article_plans:
                # Get outline based on intent
                outline = common_headings[:5] if common_headings else self._generate_outline_for_intent(plan.intent)

                article = ArticleIdea(
                    title=plan.title,
                    target_keywords=[plan.target_keyword] + plan.sub_keywords[:3],
                    suggested_outline=outline,
                    word_count=plan.word_count,
                    content_type=self._intent_to_content_type(plan.intent),
                    priority=self._calculate_priority(plan.target_keyword)
                )
                articles.append(article)
        else:
            # Fallback: use research-based article titles
            for title in article_titles[:5]:
                article = ArticleIdea(
                    title=title,
                    target_keywords=[cluster_keyword],
                    suggested_outline=common_headings[:5] if common_headings else self._generate_outline(title),
                    word_count=default_word_count,
                    content_type=content_type,
                    priority=self._calculate_priority(cluster_keyword)
                )
                articles.append(article)

        return ClusterPage(
            topic=topic.topic,
            primary_keyword=cluster_keyword,
            secondary_keywords=self._get_secondary_keywords(
                topic.suggested_keywords,
                metrics_dict
            ),
            articles=articles,
            description=topic.description
        )

    def _intent_to_content_type(self, intent: str) -> str:
        """Map search intent to content type."""
        intent_map = {
            "informational": "guide",
            "how_to": "tutorial",
            "comparison": "comparison",
            "commercial": "review",
            "troubleshooting": "troubleshooting-guide"
        }
        return intent_map.get(intent, "guide")

    def _get_or_create_keyword(
        self,
        keyword_text: str,
        metrics_dict: dict[str, Keyword],
        suggested_keywords: list[str]
    ) -> Keyword:
        """Get keyword with metrics or create a basic one"""

        # Try exact match
        if keyword_text.lower() in metrics_dict:
            return metrics_dict[keyword_text.lower()]

        # Try suggested keywords
        for kw in suggested_keywords:
            if kw.lower() in metrics_dict:
                return metrics_dict[kw.lower()]

        # Create basic keyword
        return Keyword(keyword=keyword_text)

    def _get_secondary_keywords(
        self,
        suggested: list[str],
        metrics_dict: dict[str, Keyword]
    ) -> list[Keyword]:
        """Get secondary keywords with metrics"""
        keywords = []
        for kw in suggested[:5]:
            if kw.lower() in metrics_dict:
                keywords.append(metrics_dict[kw.lower()])
            else:
                keywords.append(Keyword(keyword=kw))
        return keywords

    def _detect_intent(self, text: str) -> str:
        """Detect the search intent of a keyword or title."""
        text_lower = text.lower()

        # How-to / Tutorial
        if any(p in text_lower for p in ["how to", "how do", "tutorial", "guide to", "step by step", "setup", "set up"]):
            return "how_to"

        # Comparison
        if any(p in text_lower for p in [" vs ", "versus", "compare", "comparison", "best ", "top ", "alternatives"]):
            return "comparison"

        # Commercial / Review
        if any(p in text_lower for p in ["review", "pricing", "cost", "price", "buy", "purchase", "free", "cheap"]):
            return "commercial"

        # Troubleshooting
        if any(p in text_lower for p in ["not working", "error", "fix", "problem", "issue", "won't", "can't", "failed"]):
            return "troubleshooting"

        # Default to informational
        return "informational"

    def _generate_outline(self, title: str) -> list[str]:
        """Generate an outline for an article based on detected intent."""
        intent = self._detect_intent(title)
        return self._generate_outline_for_intent(intent)

    def _generate_outline_for_intent(self, intent: str) -> list[str]:
        """Generate appropriate outline based on search intent."""
        outlines = {
            "informational": [
                "Introduction",
                "What is [Topic]",
                "How [Topic] Works",
                "Key Benefits",
                "Common Use Cases",
                "Getting Started",
                "Conclusion"
            ],
            "how_to": [
                "Introduction",
                "Prerequisites",
                "Step 1: Getting Started",
                "Step 2: Core Process",
                "Step 3: Advanced Tips",
                "Common Mistakes to Avoid",
                "Conclusion"
            ],
            "comparison": [
                "Introduction",
                "Quick Comparison Table",
                "Option A Overview",
                "Option B Overview",
                "Key Differences",
                "Which Should You Choose?",
                "Final Verdict"
            ],
            "commercial": [
                "Introduction",
                "Key Features",
                "Pricing and Plans",
                "Pros and Cons",
                "User Reviews",
                "Alternatives to Consider",
                "Final Verdict"
            ],
            "troubleshooting": [
                "Introduction",
                "Common Causes",
                "Quick Fixes",
                "Step-by-Step Solutions",
                "When to Seek Help",
                "Prevention Tips",
                "Conclusion"
            ]
        }
        return outlines.get(intent, outlines["informational"])

    def _calculate_priority(self, keyword: Keyword) -> int:
        """Calculate priority based on opportunity (1-5)"""
        if not keyword.volume or not keyword.kd:
            return 3

        # High volume, low difficulty = high priority
        score = (keyword.volume / 1000) * ((100 - keyword.kd) / 100)

        if score > 100:
            return 1
        elif score > 50:
            return 2
        elif score > 20:
            return 3
        elif score > 5:
            return 4
        else:
            return 5

    async def _generate_linking_strategy(self, pillar: PillarPage) -> str:
        """Generate internal linking strategy using Claude"""

        # Build context for Claude
        cluster_names = [c.topic for c in pillar.clusters]
        total_articles = sum(len(c.articles) for c in pillar.clusters)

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
                        "content": f"""Create a brief internal linking strategy for this topical map:

Pillar Topic: {pillar.topic}
Clusters: {', '.join(cluster_names)}
Total Articles: {total_articles}

Provide a 2-3 sentence strategy for internal linking that maximizes topical authority."""
                    }]
                }
            )

            if response.status_code == 200:
                data = response.json()
                return data.get("content", [{}])[0].get("text", "")
            else:
                return f"Link all cluster pages to the pillar '{pillar.topic}'. Cross-link related articles within clusters. Use keyword-rich anchor text."


async def build_topical_map(
    seed_keyword: str,
    research: ResearchResult,
    serp_analyses: dict[str, SERPAnalysis],
    metrics: MetricsResult
) -> TopicalMap:
    """Convenience function to build a topical map"""
    agent = ContentStructurerAgent()
    return await agent.structure_topical_map(seed_keyword, research, serp_analyses, metrics)
