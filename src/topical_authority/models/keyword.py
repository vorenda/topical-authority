"""Keyword model with SEO metrics."""

from typing import Optional
from pydantic import BaseModel, Field


class Keyword(BaseModel):
    """
    Keyword with SEO metrics.

    Represents a keyword phrase with associated search metrics such as volume,
    difficulty, cost-per-click, and search intent.
    """

    keyword: str = Field(
        ...,
        description="The keyword phrase",
        min_length=1
    )

    volume: Optional[int] = Field(
        None,
        description="Monthly search volume",
        ge=0
    )

    kd: Optional[int] = Field(
        None,
        description="Keyword difficulty score (0-100)",
        ge=0,
        le=100
    )

    cpc: Optional[float] = Field(
        None,
        description="Cost per click in USD",
        ge=0
    )

    intent: Optional[str] = Field(
        None,
        description="Search intent (informational, commercial, transactional, navigational)"
    )

    trend: Optional[str] = Field(
        None,
        description="Trend direction (up, down, stable)"
    )

    serp_features: Optional[list[str]] = Field(
        default=None,
        description="SERP features present (e.g., featured_snippet, people_also_ask, knowledge_panel)"
    )

    class Config:
        """Pydantic model configuration."""
        json_schema_extra = {
            "example": {
                "keyword": "best running shoes",
                "volume": 165000,
                "kd": 72,
                "cpc": 1.25,
                "intent": "commercial",
                "trend": "up",
                "serp_features": ["featured_snippet", "people_also_ask"]
            }
        }
