"""Topical map models for pillar pages and content clusters."""

from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, computed_field
from .keyword import Keyword
from .article import ArticleIdea


class ClusterPage(BaseModel):
    """
    A cluster/subtopic within the pillar content.

    Represents a content cluster that groups related articles around a
    specific subtopic, with its own primary and secondary keywords.
    """

    topic: str = Field(
        ...,
        description="Cluster topic name",
        min_length=1
    )

    primary_keyword: Keyword = Field(
        ...,
        description="Main keyword for this cluster"
    )

    secondary_keywords: list[Keyword] = Field(
        default_factory=list,
        description="Supporting keywords for the cluster"
    )

    articles: list[ArticleIdea] = Field(
        default_factory=list,
        description="Articles within this cluster"
    )

    description: Optional[str] = Field(
        None,
        description="Brief description of cluster content"
    )

    @computed_field
    @property
    def article_count(self) -> int:
        """Count of articles in this cluster."""
        return len(self.articles)

    class Config:
        """Pydantic model configuration."""
        json_schema_extra = {
            "example": {
                "topic": "Project Management Methodologies",
                "primary_keyword": {
                    "keyword": "project management methodologies",
                    "volume": 12000,
                    "kd": 55,
                    "intent": "informational"
                },
                "secondary_keywords": [
                    {
                        "keyword": "agile methodology",
                        "volume": 18000,
                        "kd": 48
                    },
                    {
                        "keyword": "waterfall methodology",
                        "volume": 8500,
                        "kd": 42
                    }
                ],
                "articles": [
                    {
                        "title": "Agile vs Waterfall: Complete Comparison",
                        "word_count": 2500
                    }
                ],
                "description": "Comprehensive coverage of project management methodologies"
            }
        }


class PillarPage(BaseModel):
    """
    The main pillar content page.

    Represents the central hub page that covers the main topic
    comprehensively and links to all related cluster pages.
    """

    topic: str = Field(
        ...,
        description="Pillar topic name",
        min_length=1
    )

    primary_keyword: Keyword = Field(
        ...,
        description="Main keyword for pillar page"
    )

    secondary_keywords: list[Keyword] = Field(
        default_factory=list,
        description="Supporting keywords for the pillar"
    )

    clusters: list[ClusterPage] = Field(
        default_factory=list,
        description="Topic clusters under this pillar"
    )

    description: Optional[str] = Field(
        None,
        description="Brief description of pillar content"
    )

    @computed_field
    @property
    def cluster_count(self) -> int:
        """Count of clusters in this pillar."""
        return len(self.clusters)

    @computed_field
    @property
    def total_articles(self) -> int:
        """Total count of all articles across all clusters."""
        return sum(cluster.article_count for cluster in self.clusters)

    class Config:
        """Pydantic model configuration."""
        json_schema_extra = {
            "example": {
                "topic": "Complete Guide to Project Management",
                "primary_keyword": {
                    "keyword": "project management",
                    "volume": 165000,
                    "kd": 72,
                    "intent": "informational"
                },
                "secondary_keywords": [
                    {
                        "keyword": "project management guide",
                        "volume": 5400,
                        "kd": 58
                    }
                ],
                "clusters": [],
                "description": "Comprehensive project management resource hub"
            }
        }


class TopicalMap(BaseModel):
    """
    Complete topical map for a seed keyword.

    Represents the full topical authority structure including the pillar page,
    all clusters, and associated articles, along with internal linking strategy.
    """

    seed_keyword: str = Field(
        ...,
        description="Original seed keyword used for generation",
        min_length=1
    )

    pillar: PillarPage = Field(
        ...,
        description="Main pillar page with all clusters"
    )

    internal_linking_strategy: Optional[str] = Field(
        None,
        description="Recommended internal linking approach"
    )

    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Timestamp when the topical map was created"
    )

    @computed_field
    @property
    def total_articles(self) -> int:
        """Count all articles across all clusters."""
        return self.pillar.total_articles

    @computed_field
    @property
    def total_clusters(self) -> int:
        """Count total number of clusters."""
        return self.pillar.cluster_count

    @computed_field
    @property
    def total_keywords(self) -> int:
        """Count all unique keywords across pillar and clusters."""
        keywords = {self.pillar.primary_keyword.keyword}
        keywords.update(kw.keyword for kw in self.pillar.secondary_keywords)

        for cluster in self.pillar.clusters:
            keywords.add(cluster.primary_keyword.keyword)
            keywords.update(kw.keyword for kw in cluster.secondary_keywords)
            for article in cluster.articles:
                keywords.update(kw.keyword for kw in article.target_keywords)

        return len(keywords)

    class Config:
        """Pydantic model configuration."""
        json_schema_extra = {
            "example": {
                "seed_keyword": "project management",
                "pillar": {
                    "topic": "Complete Guide to Project Management",
                    "primary_keyword": {
                        "keyword": "project management",
                        "volume": 165000,
                        "kd": 72
                    },
                    "clusters": [
                        {
                            "topic": "Project Management Methodologies",
                            "primary_keyword": {
                                "keyword": "project management methodologies",
                                "volume": 12000,
                                "kd": 55
                            },
                            "articles": [
                                {
                                    "title": "Agile vs Waterfall: Complete Comparison",
                                    "word_count": 2500
                                }
                            ]
                        }
                    ]
                },
                "internal_linking_strategy": "Hub and spoke model with pillar linking to all clusters",
                "total_articles": 45
            }
        }
