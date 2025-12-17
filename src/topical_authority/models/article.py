"""Article idea model with target keywords and content structure."""

from typing import Optional
from pydantic import BaseModel, Field
from .keyword import Keyword


class ArticleIdea(BaseModel):
    """
    Article idea with target keywords and content structure.

    Represents a content idea with associated keywords, suggested outline,
    word count, and metadata for content planning and prioritization.
    """

    title: str = Field(
        ...,
        description="Suggested article title",
        min_length=1
    )

    target_keywords: list[Keyword] = Field(
        default_factory=list,
        description="Target keywords for this article"
    )

    suggested_outline: list[str] = Field(
        default_factory=list,
        description="Suggested H2/H3 sections"
    )

    word_count: int = Field(
        default=1500,
        description="Recommended word count",
        ge=500,
        le=10000
    )

    content_type: Optional[str] = Field(
        None,
        description="Content type (guide, tutorial, comparison, listicle, etc.)"
    )

    priority: Optional[int] = Field(
        None,
        description="Priority ranking 1-5",
        ge=1,
        le=5
    )

    internal_links_to: Optional[list[str]] = Field(
        default=None,
        description="Suggested internal link targets"
    )

    class Config:
        """Pydantic model configuration."""
        json_schema_extra = {
            "example": {
                "title": "Agile vs Waterfall: Complete Comparison Guide",
                "target_keywords": [
                    {
                        "keyword": "agile vs waterfall",
                        "volume": 8100,
                        "kd": 45,
                        "intent": "informational"
                    },
                    {
                        "keyword": "agile waterfall difference",
                        "volume": 2400,
                        "kd": 38,
                        "intent": "informational"
                    }
                ],
                "suggested_outline": [
                    "Introduction to Agile and Waterfall",
                    "Key Differences Between Agile and Waterfall",
                    "When to Use Agile Methodology",
                    "When to Use Waterfall Methodology",
                    "Hybrid Approaches",
                    "Conclusion and Recommendations"
                ],
                "word_count": 2500,
                "content_type": "comparison",
                "priority": 1,
                "internal_links_to": [
                    "what-is-agile-methodology",
                    "waterfall-methodology-guide",
                    "project-management-best-practices"
                ]
            }
        }
