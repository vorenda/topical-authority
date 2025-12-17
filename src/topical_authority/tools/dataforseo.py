"""DataForSEO API tool for keyword metrics"""

import logging
import httpx
import base64
from typing import Optional
from pydantic import BaseModel, Field

from ..config import get_settings
from ..models.keyword import Keyword
from .cache import get_cache
from ..utils.rate_limiter import get_rate_limiter_manager

logger = logging.getLogger(__name__)


class KeywordMetrics(BaseModel):
    """Keyword metrics from DataForSEO"""
    keyword: str
    volume: Optional[int] = None
    kd: Optional[int] = None
    cpc: Optional[float] = None
    competition: Optional[float] = None


class DataForSEOTool:
    """Tool for fetching keyword metrics from DataForSEO API"""

    BASE_URL = "https://api.dataforseo.com/v3"
    SOURCE_NAME = "dataforseo"

    def __init__(self, login: Optional[str] = None, password: Optional[str] = None):
        """
        Initialize the DataForSEO tool.

        Args:
            login: DataForSEO login (uses settings if not provided)
            password: DataForSEO password (uses settings if not provided)
        """
        settings = get_settings()
        self.login = login or settings.dataforseo_login
        self.password = password or (
            settings.dataforseo_password.get_secret_value()
            if settings.dataforseo_password else None
        )
        self.cache = get_cache()
        self.rate_limiter = get_rate_limiter_manager()

        # Location settings from config (US-only)
        self.location_code = settings.target_location_code
        self.language_code = settings.target_language

    @property
    def is_configured(self) -> bool:
        """Check if DataForSEO credentials are configured"""
        return bool(self.login and self.password)

    @property
    def _auth_header(self) -> str:
        """Generate Basic auth header"""
        if not self.is_configured:
            raise ValueError("DataForSEO credentials not configured")
        credentials = f"{self.login}:{self.password}"
        encoded = base64.b64encode(credentials.encode()).decode()
        return f"Basic {encoded}"

    async def get_keyword_metrics(
        self,
        keywords: list[str],
        use_cache: bool = True
    ) -> list[KeywordMetrics]:
        """
        Get search volume and metrics for keywords (US-only).

        Args:
            keywords: List of keywords to analyze
            use_cache: Whether to use cached results

        Returns:
            List of KeywordMetrics
        """
        results = []
        keywords_to_fetch = []

        # Check cache first
        for kw in keywords:
            cache_key = f"{kw}:{self.location_code}:{self.language_code}"
            if use_cache:
                cached = self.cache.get(self.SOURCE_NAME, cache_key)
                if cached:
                    results.append(KeywordMetrics(**cached))
                    continue
            keywords_to_fetch.append(kw)

        if not keywords_to_fetch:
            return results

        # Rate limit
        await self.rate_limiter.acquire(self.SOURCE_NAME, rpm=60)

        # Prepare request
        post_data = [{
            "keywords": keywords_to_fetch,
            "location_code": self.location_code,
            "language_code": self.language_code
        }]

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.BASE_URL}/keywords_data/google/search_volume/live",
                    json=post_data,
                    headers={
                        "Authorization": self._auth_header,
                        "Content-Type": "application/json"
                    }
                )

                if response.status_code == 401:
                    logger.error("DataForSEO authentication failed (401) - check credentials")
                    raise ValueError("DataForSEO credentials invalid")
                elif response.status_code == 402:
                    logger.error("DataForSEO insufficient credits (402)")
                    raise ValueError("DataForSEO account has insufficient credits")

                response.raise_for_status()
                data = response.json()

        except httpx.HTTPStatusError as e:
            logger.error(f"DataForSEO API error: {e.response.status_code}")
            raise
        except httpx.TimeoutException:
            logger.error("DataForSEO request timeout")
            raise
        except Exception as e:
            logger.error(f"DataForSEO request failed: {e}")
            raise

        # Parse response
        if data.get("tasks") and data["tasks"][0].get("result"):
            for item in data["tasks"][0]["result"]:
                metrics = KeywordMetrics(
                    keyword=item.get("keyword", ""),
                    volume=item.get("search_volume"),
                    cpc=item.get("cpc"),
                    competition=item.get("competition")
                )
                results.append(metrics)

                # Cache result
                if use_cache:
                    cache_key = f"{metrics.keyword}:{self.location_code}:{self.language_code}"
                    self.cache.set(self.SOURCE_NAME, cache_key, metrics.model_dump())

        # Log results
        valid_count = sum(1 for r in results if r.volume is not None)
        logger.debug(f"DataForSEO search_volume: {valid_count}/{len(results)} keywords with volume")

        return results

    async def get_keyword_difficulty(
        self,
        keywords: list[str],
        use_cache: bool = True
    ) -> dict[str, int]:
        """
        Get keyword difficulty scores (US-only).

        Args:
            keywords: List of keywords
            use_cache: Whether to use cache

        Returns:
            Dict mapping keyword to difficulty score
        """
        cache_prefix = "kd"
        results = {}
        keywords_to_fetch = []

        # Check cache
        for kw in keywords:
            cache_key = f"{cache_prefix}:{kw}:{self.location_code}"
            if use_cache:
                cached = self.cache.get(self.SOURCE_NAME, cache_key)
                if cached is not None:
                    results[kw] = cached
                    continue
            keywords_to_fetch.append(kw)

        if not keywords_to_fetch:
            return results

        await self.rate_limiter.acquire(self.SOURCE_NAME, rpm=60)

        post_data = [{
            "keywords": keywords_to_fetch,
            "location_code": self.location_code,
            "language_code": self.language_code
        }]

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.BASE_URL}/dataforseo_labs/google/bulk_keyword_difficulty/live",
                    json=post_data,
                    headers={
                        "Authorization": self._auth_header,
                        "Content-Type": "application/json"
                    }
                )

                if response.status_code == 401:
                    logger.error("DataForSEO authentication failed (401) - check credentials")
                    raise ValueError("DataForSEO credentials invalid")
                elif response.status_code == 402:
                    logger.error("DataForSEO insufficient credits (402)")
                    raise ValueError("DataForSEO account has insufficient credits")

                response.raise_for_status()
                data = response.json()

        except httpx.HTTPStatusError as e:
            logger.error(f"DataForSEO KD API error: {e.response.status_code}")
            raise
        except httpx.TimeoutException:
            logger.error("DataForSEO KD request timeout")
            raise
        except Exception as e:
            logger.error(f"DataForSEO KD request failed: {e}")
            raise

        if data.get("tasks") and data["tasks"][0].get("result"):
            # bulk_keyword_difficulty returns items nested in result[0]["items"]
            result_data = data["tasks"][0]["result"]
            if result_data and len(result_data) > 0:
                items = result_data[0].get("items") or []  # Handle null items
                for item in items:
                    kw = item.get("keyword", "")
                    kd = item.get("keyword_difficulty")
                    if kw and kd is not None:
                        results[kw] = int(kd)
                        if use_cache:
                            cache_key = f"{cache_prefix}:{kw}:{self.location_code}"
                            self.cache.set(self.SOURCE_NAME, cache_key, int(kd))

        # Log results
        logger.debug(f"DataForSEO keyword_difficulty: {len(results)} keywords with KD")

        return results

    async def get_full_keyword_data(
        self,
        keywords: list[str],
        use_cache: bool = True
    ) -> list[Keyword]:
        """
        Get complete keyword data including volume and difficulty (US-only).

        Returns:
            List of Keyword models with all available metrics
        """
        if not self.is_configured:
            raise ValueError("DataForSEO credentials not configured")

        # Get metrics and difficulty in parallel
        import asyncio
        metrics_task = self.get_keyword_metrics(keywords, use_cache)
        kd_task = self.get_keyword_difficulty(keywords, use_cache)

        metrics_list, kd_dict = await asyncio.gather(metrics_task, kd_task)

        # Combine results
        results = []
        metrics_dict = {m.keyword: m for m in metrics_list}

        for kw in keywords:
            m = metrics_dict.get(kw)
            kd = kd_dict.get(kw)
            results.append(Keyword(
                keyword=kw,
                volume=m.volume if m else None,
                kd=kd,
                cpc=m.cpc if m else None
            ))

        # Log combined results
        valid_volume = sum(1 for r in results if r.volume is not None)
        valid_kd = sum(1 for r in results if r.kd is not None)
        logger.info(f"DataForSEO full data: {valid_volume} with volume, {valid_kd} with KD out of {len(results)}")

        return results

    async def get_keyword_suggestions(
        self,
        seed_keyword: str,
        limit: int = 50,
        min_volume: int = 50,
        use_cache: bool = True
    ) -> list[Keyword]:
        """
        Get keyword suggestions/variations for a seed keyword (US-only).

        Uses DataForSEO Labs keyword_suggestions endpoint to find
        related keywords with search volume.

        Args:
            seed_keyword: The seed keyword to get suggestions for
            limit: Maximum number of suggestions to return
            min_volume: Minimum search volume filter
            use_cache: Whether to use cached results

        Returns:
            List of Keyword models with volume and difficulty
        """
        cache_key = f"suggestions:{seed_keyword}:{self.location_code}:{limit}"

        # Check cache first
        if use_cache:
            cached = self.cache.get(self.SOURCE_NAME, cache_key)
            if cached:
                return [Keyword(**kw) for kw in cached]

        await self.rate_limiter.acquire(self.SOURCE_NAME, rpm=60)

        post_data = [{
            "keyword": seed_keyword,
            "location_code": self.location_code,
            "language_code": self.language_code,
            "limit": limit,
            "include_seed_keyword": False,
            "filters": [
                ["keyword_info.search_volume", ">=", min_volume]
            ]
        }]

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.BASE_URL}/dataforseo_labs/google/keyword_suggestions/live",
                    json=post_data,
                    headers={
                        "Authorization": self._auth_header,
                        "Content-Type": "application/json"
                    }
                )

                if response.status_code == 401:
                    logger.error("DataForSEO authentication failed (401) - check credentials")
                    raise ValueError("DataForSEO credentials invalid")
                elif response.status_code == 402:
                    logger.error("DataForSEO insufficient credits (402)")
                    raise ValueError("DataForSEO account has insufficient credits")

                response.raise_for_status()
                data = response.json()

        except httpx.HTTPStatusError as e:
            logger.error(f"DataForSEO keyword_suggestions API error: {e.response.status_code}")
            raise
        except httpx.TimeoutException:
            logger.error("DataForSEO keyword_suggestions request timeout")
            raise
        except Exception as e:
            logger.error(f"DataForSEO keyword_suggestions failed: {e}")
            raise

        results = []
        if data.get("tasks") and data["tasks"][0].get("result"):
            result_data = data["tasks"][0]["result"]
            if result_data and len(result_data) > 0:
                items = result_data[0].get("items") or []  # Handle null items
                for item in items:
                    kw_text = item.get("keyword", "")
                    kw_info = item.get("keyword_info", {})
                    kw_props = item.get("keyword_properties", {})
                    search_intent = item.get("search_intent_info", {})

                    if kw_text:
                        results.append(Keyword(
                            keyword=kw_text,
                            volume=kw_info.get("search_volume"),
                            kd=kw_props.get("keyword_difficulty"),
                            cpc=kw_info.get("cpc"),
                            intent=search_intent.get("main_intent")
                        ))

        # Cache results
        if use_cache and results:
            self.cache.set(self.SOURCE_NAME, cache_key, [kw.model_dump() for kw in results])

        logger.info(f"DataForSEO keyword_suggestions for '{seed_keyword}': {len(results)} suggestions")

        return results
