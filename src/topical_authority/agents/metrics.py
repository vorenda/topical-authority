"""Metrics agent for fetching keyword SEO data"""

import logging
from pydantic import BaseModel, Field

from ..config import get_settings
from ..models.keyword import Keyword
from ..tools.dataforseo import DataForSEOTool
from ..utils.prompts import get_agent_prompt

logger = logging.getLogger(__name__)


def _has_valid_metrics(keywords: list[Keyword]) -> bool:
    """
    Check if at least some keywords have actual metric data (not all null).

    Args:
        keywords: List of Keyword objects to validate

    Returns:
        True if at least 20% of keywords have volume or kd data
    """
    if not keywords:
        return False
    valid_count = sum(1 for kw in keywords if kw.volume is not None or kw.kd is not None)
    # Require at least 1 keyword or 20% to have valid metrics
    return valid_count >= max(1, len(keywords) * 0.2)


class MetricsResult(BaseModel):
    """Result from metrics agent"""
    keywords: list[Keyword] = Field(default_factory=list)
    source: str = Field(default="dataforseo", description="Data source used")
    failed_keywords: list[str] = Field(default_factory=list, description="Keywords that failed to fetch")


class MetricsAgent:
    """Agent for fetching keyword metrics from DataForSEO"""

    def __init__(self):
        """Initialize the metrics agent."""
        self.settings = get_settings()
        self.system_prompt = get_agent_prompt("metrics")
        self.dataforseo_tool = DataForSEOTool()

    async def get_metrics(
        self,
        keywords: list[str]
    ) -> MetricsResult:
        """
        Get SEO metrics for a list of keywords (US-only).

        Args:
            keywords: List of keywords to fetch metrics for

        Returns:
            MetricsResult with keyword data
        """
        # Check if DataForSEO is configured
        if not self.dataforseo_tool.is_configured:
            logger.error("DataForSEO credentials not configured")
            return MetricsResult(
                keywords=[],
                source="dataforseo",
                failed_keywords=keywords
            )

        try:
            logger.info(f"Fetching metrics from DataForSEO for {len(keywords)} keywords (US)")

            keyword_data = await self.dataforseo_tool.get_full_keyword_data(
                keywords=keywords
            )

            # Log metrics quality
            valid_volume = sum(1 for kw in keyword_data if kw.volume is not None)
            valid_kd = sum(1 for kw in keyword_data if kw.kd is not None)
            logger.info(f"DataForSEO response: {len(keyword_data)} keywords, {valid_volume} with volume, {valid_kd} with KD")

            if not _has_valid_metrics(keyword_data):
                logger.warning("DataForSEO returned no valid metrics")

            return MetricsResult(
                keywords=keyword_data,
                source="dataforseo",
                failed_keywords=[]
            )
        except Exception as e:
            logger.error(f"DataForSEO API error: {e}")
            return MetricsResult(
                keywords=[],
                source="dataforseo",
                failed_keywords=keywords
            )

    async def enrich_keywords(
        self,
        keywords: list[Keyword]
    ) -> list[Keyword]:
        """
        Enrich existing Keyword objects with metrics (US-only).

        Args:
            keywords: List of Keyword objects (may have partial data)

        Returns:
            List of enriched Keyword objects
        """
        # Get keywords that need metrics
        keywords_to_fetch = [
            kw.keyword for kw in keywords
            if kw.volume is None or kw.kd is None
        ]

        if not keywords_to_fetch:
            return keywords

        # Fetch metrics
        result = await self.get_metrics(keywords_to_fetch)

        # Create lookup dict
        metrics_dict = {kw.keyword.lower(): kw for kw in result.keywords}

        # Enrich original keywords
        enriched = []
        for kw in keywords:
            fetched = metrics_dict.get(kw.keyword.lower())
            if fetched:
                enriched.append(Keyword(
                    keyword=kw.keyword,
                    volume=fetched.volume if fetched.volume else kw.volume,
                    kd=fetched.kd if fetched.kd else kw.kd,
                    cpc=fetched.cpc if fetched.cpc else kw.cpc,
                    intent=kw.intent,
                    trend=kw.trend,
                    serp_features=kw.serp_features
                ))
            else:
                enriched.append(kw)

        return enriched

    def prioritize_keywords(
        self,
        keywords: list[Keyword],
        min_volume: int = 100,
        max_kd: int = 70
    ) -> list[Keyword]:
        """
        Prioritize keywords based on opportunity score.

        High volume + low difficulty = high opportunity

        Args:
            keywords: List of keywords with metrics
            min_volume: Minimum volume threshold
            max_kd: Maximum keyword difficulty threshold

        Returns:
            Sorted list of keywords by opportunity
        """
        def opportunity_score(kw: Keyword) -> float:
            volume = kw.volume or 0
            kd = kw.kd or 50

            if volume < min_volume or kd > max_kd:
                return 0

            # Score: volume * (100 - kd) / 100
            return volume * (100 - kd) / 100

        # Filter and sort by opportunity
        filtered = [kw for kw in keywords if opportunity_score(kw) > 0]
        return sorted(filtered, key=opportunity_score, reverse=True)


async def fetch_keyword_metrics(keywords: list[str]) -> MetricsResult:
    """Convenience function to fetch keyword metrics"""
    agent = MetricsAgent()
    return await agent.get_metrics(keywords)
