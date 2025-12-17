"""Orchestrator agent that coordinates topical map generation"""

import logging
from typing import Optional, Callable
from pydantic import BaseModel, Field
import asyncio

from ..config import get_settings
from ..utils.prompts import get_agent_prompt
from ..models.topical_map import TopicalMap
from ..models.keyword import Keyword
from .research import ResearchAgent, ResearchResult
from .serp_analyzer import SERPAnalyzerAgent, SERPAnalysis
from .metrics import MetricsAgent, MetricsResult
from .content_structurer import ContentStructurerAgent
from ..tools.jina_reader import JinaReaderTool
from ..tools.dataforseo import DataForSEOTool
from ..services.article_decider import ArticleDecider, ArticlePlan

logger = logging.getLogger(__name__)


class GenerationProgress(BaseModel):
    """Progress update during generation"""
    stage: str = Field(..., description="Current stage name")
    progress: float = Field(..., ge=0, le=100, description="Progress percentage")
    message: str = Field(..., description="Status message")


class OrchestratorAgent:
    """Main coordinator for topical map generation"""

    def __init__(self, api_key: Optional[str] = None):
        """Initialize the orchestrator with all sub-agents."""
        settings = get_settings()
        self.api_key = api_key or settings.anthropic_api_key.get_secret_value()
        self.system_prompt = get_agent_prompt("orchestrator")

        # Initialize sub-agents
        self.research_agent = ResearchAgent(api_key)
        self.serp_agent = SERPAnalyzerAgent(api_key)
        self.metrics_agent = MetricsAgent()
        self.content_agent = ContentStructurerAgent(api_key)

        # Initialize tools
        self.jina_tool = JinaReaderTool()
        self.dataforseo_tool = DataForSEOTool()
        self.article_decider = ArticleDecider()

    async def generate_topical_map(
        self,
        seed_keyword: str,
        num_clusters: int = 10,
        articles_per_cluster: int = 5,
        progress_callback: Optional[Callable[[GenerationProgress], None]] = None
    ) -> TopicalMap:
        """
        Generate a complete topical map for a seed keyword.

        Args:
            seed_keyword: The seed keyword to build the map around
            num_clusters: Number of cluster subtopics to generate
            articles_per_cluster: Number of article ideas per cluster
            progress_callback: Optional callback for progress updates

        Returns:
            Complete TopicalMap with pillar, clusters, and articles
        """

        def update_progress(stage: str, progress: float, message: str):
            if progress_callback:
                progress_callback(GenerationProgress(
                    stage=stage,
                    progress=progress,
                    message=message
                ))

        # Stage 1: Research (0-25%)
        update_progress("research", 0, f"Researching topics for '{seed_keyword}'...")
        research_result = await self.research_agent.discover_topics(
            seed_keyword=seed_keyword,
            num_clusters=num_clusters,
            articles_per_cluster=articles_per_cluster
        )
        update_progress("research", 25, f"Found {len(research_result.cluster_topics)} cluster topics")

        # Stage 2: Gather all keywords for metrics (25-40%)
        update_progress("metrics", 25, "Collecting keywords for metrics analysis...")
        all_keywords = self._collect_keywords(seed_keyword, research_result)
        update_progress("metrics", 30, f"Fetching metrics for {len(all_keywords)} keywords...")

        metrics_result = await self.metrics_agent.get_metrics(all_keywords)
        update_progress("metrics", 40, f"Retrieved metrics from {metrics_result.source}")

        # Stage 3: SERP Analysis (40-70%)
        update_progress("serp", 40, "Analyzing search results...")
        serp_analyses = {}

        # Analyze pillar and all clusters using real SERP data
        topics_to_analyze = [research_result.pillar_topic.topic]
        topics_to_analyze.extend([c.topic for c in research_result.cluster_topics])

        for i, topic in enumerate(topics_to_analyze):
            progress = 40 + (i / len(topics_to_analyze)) * 30
            update_progress("serp", progress, f"Analyzing SERP for '{topic}'...")

            try:
                # Search Google via JinaAI
                search_results = await self.jina_tool.search(topic, num_results=5)

                if search_results:
                    # Extract URLs and analyze with SERP agent
                    urls = [r.url for r in search_results]
                    analysis = await self.serp_agent.analyze_serp(topic, urls, max_results=5)
                    serp_analyses[topic] = analysis
                    logger.info(f"SERP analysis for '{topic}': avg {analysis.avg_word_count} words, recommended {analysis.recommended_word_count}")
                else:
                    # Fallback if no search results
                    logger.warning(f"No search results for '{topic}', using KD-based estimation")
                    serp_analyses[topic] = self._create_fallback_serp_analysis(topic, metrics_result)

            except Exception as e:
                logger.error(f"SERP analysis failed for '{topic}': {e}")
                serp_analyses[topic] = self._create_fallback_serp_analysis(topic, metrics_result)

        update_progress("serp", 70, f"Analyzed {len(serp_analyses)} topics")

        # Stage 4: Article Planning (70-85%)
        update_progress("articles", 70, "Planning articles based on sub-keywords...")
        article_plans_by_cluster: dict[str, list[ArticlePlan]] = {}

        for i, cluster_topic in enumerate(research_result.cluster_topics):
            progress = 70 + (i / len(research_result.cluster_topics)) * 15
            update_progress("articles", progress, f"Planning articles for '{cluster_topic.topic}'...")

            # Get cluster keyword with metrics
            cluster_keyword = self._get_cluster_keyword(cluster_topic.topic, metrics_result)

            # Get SERP word count recommendation
            serp_analysis = serp_analyses.get(cluster_topic.topic)
            serp_word_count = serp_analysis.recommended_word_count if serp_analysis else None

            try:
                # Fetch sub-keywords from DataForSEO
                sub_keywords = await self.dataforseo_tool.get_keyword_suggestions(
                    cluster_topic.topic,
                    limit=30,
                    min_volume=50
                )
                logger.info(f"Found {len(sub_keywords)} sub-keywords for '{cluster_topic.topic}'")

                # Use ArticleDecider to determine articles
                article_plans = self.article_decider.decide_articles(
                    cluster_keyword=cluster_keyword,
                    sub_keywords=sub_keywords,
                    max_articles=articles_per_cluster,
                    serp_word_count=serp_word_count
                )
                article_plans_by_cluster[cluster_topic.topic] = article_plans
                logger.info(f"Planned {len(article_plans)} articles for '{cluster_topic.topic}'")

            except Exception as e:
                logger.error(f"Article planning failed for '{cluster_topic.topic}': {e}")
                update_progress("error", progress, f"Article planning failed: {e}")
                raise RuntimeError(
                    f"Article planning failed for '{cluster_topic.topic}': {e}. "
                    "Check DataForSEO credits or API status."
                ) from e

        update_progress("articles", 85, f"Planned articles for {len(article_plans_by_cluster)} clusters")

        # Stage 5: Structure Content (85-95%)
        update_progress("structure", 85, "Organizing content structure...")
        topical_map = await self.content_agent.structure_topical_map(
            seed_keyword=seed_keyword,
            research=research_result,
            serp_analyses=serp_analyses,
            metrics=metrics_result,
            article_plans=article_plans_by_cluster
        )
        update_progress("structure", 95, "Content structure complete")

        # Stage 6: Final Assembly (95-100%)
        update_progress("finalize", 95, "Finalizing topical map...")

        # Enrich keywords with any missing metrics
        for cluster in topical_map.pillar.clusters:
            cluster.primary_keyword = await self._enrich_keyword(
                cluster.primary_keyword,
                metrics_result
            )

        update_progress("complete", 100, f"Generated map with {topical_map.total_articles} articles across {topical_map.total_clusters} clusters")

        return topical_map

    def _collect_keywords(
        self,
        seed_keyword: str,
        research: ResearchResult
    ) -> list[str]:
        """Collect all keywords from research for metrics lookup"""
        keywords = set()

        # Add seed keyword
        keywords.add(seed_keyword)

        # Add pillar keywords
        keywords.add(research.pillar_topic.topic.lower())
        keywords.update(kw.lower() for kw in research.pillar_topic.suggested_keywords)

        # Add cluster keywords
        for cluster in research.cluster_topics:
            keywords.add(cluster.topic.lower())
            keywords.update(kw.lower() for kw in cluster.suggested_keywords)

        return list(keywords)

    def _get_cluster_keyword(
        self,
        topic: str,
        metrics_result: MetricsResult
    ) -> Keyword:
        """Get a Keyword object for a cluster topic with metrics."""
        for kw in metrics_result.keywords:
            if kw.keyword.lower() == topic.lower():
                return kw

        # Not found - return basic keyword
        return Keyword(keyword=topic)

    async def _enrich_keyword(
        self,
        keyword: Keyword,
        metrics: MetricsResult
    ) -> Keyword:
        """Enrich a keyword with metrics if missing"""

        if keyword.volume is not None and keyword.kd is not None:
            return keyword

        # Look up in metrics
        for m in metrics.keywords:
            if m.keyword.lower() == keyword.keyword.lower():
                return Keyword(
                    keyword=keyword.keyword,
                    volume=m.volume or keyword.volume,
                    kd=m.kd or keyword.kd,
                    cpc=m.cpc or keyword.cpc,
                    intent=keyword.intent,
                    trend=keyword.trend,
                    serp_features=keyword.serp_features
                )

        return keyword

    def _create_fallback_serp_analysis(
        self,
        topic: str,
        metrics_result: MetricsResult
    ) -> SERPAnalysis:
        """Create fallback SERP analysis using KD-based word count estimation."""
        # Find keyword metrics
        kd = None
        for m in metrics_result.keywords:
            if m.keyword.lower() == topic.lower():
                kd = m.kd
                break

        # KD-based word count estimation
        word_count = self._estimate_word_count_from_kd(kd)

        return SERPAnalysis(
            keyword=topic,
            results=[],
            common_headings=[],
            avg_word_count=word_count,
            recommended_content_type="guide",
            recommended_word_count=int(word_count * 1.2)
        )

    def _estimate_word_count_from_kd(self, kd: Optional[int]) -> int:
        """Estimate word count based on keyword difficulty."""
        if kd is None:
            return 2000

        if kd < 20:
            return 1200  # Low competition
        elif kd < 40:
            return 1800  # Medium-low
        elif kd < 60:
            return 2500  # Medium
        elif kd < 80:
            return 3500  # High
        else:
            return 4500  # Very high


async def generate_map(
    seed_keyword: str,
    num_clusters: int = 10,
    progress_callback: Optional[Callable[[GenerationProgress], None]] = None
) -> TopicalMap:
    """Convenience function to generate a topical map"""
    orchestrator = OrchestratorAgent()
    return await orchestrator.generate_topical_map(
        seed_keyword=seed_keyword,
        num_clusters=num_clusters,
        progress_callback=progress_callback
    )
