"""Article decider service for smart article count per cluster."""

import re
from typing import Optional
from pydantic import BaseModel, Field

from ..models.keyword import Keyword


class ArticlePlan(BaseModel):
    """A planned article with target keyword and metadata."""
    title: str = Field(..., description="Article title")
    target_keyword: Keyword = Field(..., description="Primary target keyword")
    sub_keywords: list[Keyword] = Field(default_factory=list, description="Secondary keywords")
    intent: str = Field("informational", description="Search intent")
    word_count: int = Field(2000, description="Recommended word count")
    is_primary: bool = Field(False, description="Whether this is the primary cluster article")


class ArticleDecider:
    """
    Decides how many articles to create per cluster based on sub-keyword data.

    Logic:
    1. Always create 1 primary article for the cluster keyword
    2. Add additional articles only if sub-keywords have:
       - Different search intent
       - Volume >= MIN_VOLUME_FOR_ARTICLE
       - Distinct angle (not rephrased same topic)
    """

    MIN_VOLUME_FOR_ARTICLE = 50

    # Patterns for detecting search intent
    INTENT_PATTERNS = {
        "how_to": [
            r"\bhow to\b", r"\bhow do\b", r"\bstep by step\b", r"\btutorial\b",
            r"\bguide to\b", r"\blearn\b", r"\bsetup\b", r"\bset up\b"
        ],
        "comparison": [
            r"\bvs\b", r"\bversus\b", r"\bcompare\b", r"\bcomparison\b",
            r"\bbest\b", r"\btop \d+\b", r"\balternatives?\b", r"\bor\b"
        ],
        "commercial": [
            r"\breview\b", r"\breviews\b", r"\bpricing\b", r"\bcost\b",
            r"\bprice\b", r"\bbuy\b", r"\bpurchase\b", r"\bfree\b", r"\bcheap\b"
        ],
        "troubleshooting": [
            r"\bnot working\b", r"\berror\b", r"\bfix\b", r"\bproblem\b",
            r"\bissue\b", r"\bwon't\b", r"\bcan't\b", r"\bfailed\b"
        ],
        "informational": [
            r"\bwhat is\b", r"\bwhat are\b", r"\bmeaning\b", r"\bdefinition\b",
            r"\bexplained\b", r"\bbenefits\b", r"\badvantages\b"
        ]
    }

    def detect_intent(self, keyword: str) -> str:
        """Detect the search intent of a keyword based on patterns."""
        kw_lower = keyword.lower()

        for intent, patterns in self.INTENT_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, kw_lower):
                    return intent

        return "informational"  # Default intent

    def _group_by_intent(self, keywords: list[Keyword]) -> dict[str, list[Keyword]]:
        """Group keywords by their detected search intent."""
        groups: dict[str, list[Keyword]] = {}

        for kw in keywords:
            intent = self.detect_intent(kw.keyword)
            if intent not in groups:
                groups[intent] = []
            groups[intent].append(kw)

        return groups

    def _generate_title(self, keyword: Keyword, intent: str) -> str:
        """Generate an article title based on keyword and intent."""
        kw_text = keyword.keyword.lower()

        # Strip common intent prefixes to avoid duplication
        prefixes_to_strip = [
            "how to ", "how do i ", "what is ", "what are ",
            "best ", "top ", "compare ", "review of "
        ]
        for prefix in prefixes_to_strip:
            if kw_text.startswith(prefix):
                kw_text = kw_text[len(prefix):]
                break

        kw_title = kw_text.title()

        title_templates = {
            "how_to": f"How to {kw_title}: Step-by-Step Guide",
            "comparison": f"Best {kw_title}: Complete Comparison",
            "commercial": f"{kw_title} Review: Is It Worth It?",
            "troubleshooting": f"{kw_title} Not Working? Here's How to Fix It",
            "informational": f"Complete Guide to {kw_title}"
        }

        return title_templates.get(intent, f"Complete Guide to {kw_title}")

    def decide_articles(
        self,
        cluster_keyword: Keyword,
        sub_keywords: list[Keyword],
        max_articles: int = 5,
        serp_word_count: Optional[int] = None
    ) -> list[ArticlePlan]:
        """
        Determine number and type of articles for a cluster.

        Args:
            cluster_keyword: The primary cluster keyword
            sub_keywords: Related sub-keywords from DataForSEO
            max_articles: Maximum articles to create
            serp_word_count: Word count from SERP analysis (if available)

        Returns:
            List of ArticlePlan (1 to max_articles)
        """
        articles = []

        # Determine primary article word count
        primary_word_count = serp_word_count or self._estimate_word_count(cluster_keyword.kd)

        # Detect primary intent
        primary_intent = self.detect_intent(cluster_keyword.keyword)

        # Always create 1 primary article for the cluster keyword
        primary_article = ArticlePlan(
            title=self._generate_title(cluster_keyword, primary_intent),
            target_keyword=cluster_keyword,
            sub_keywords=[],
            intent=primary_intent,
            word_count=primary_word_count,
            is_primary=True
        )
        articles.append(primary_article)

        # If no sub-keywords, return just the primary
        if not sub_keywords:
            return articles

        # Ensure sub_keywords is a list (defensive)
        sub_keywords = list(sub_keywords) if sub_keywords else []

        # Group sub-keywords by intent
        intent_groups = self._group_by_intent(sub_keywords)

        # Track which intents we've covered
        covered_intents = {primary_intent}

        # Add 1 article per distinct intent with sufficient volume
        for intent, keywords in intent_groups.items():
            if intent in covered_intents:
                # Add these keywords to the primary article as secondary
                primary_article.sub_keywords.extend(keywords[:3])
                continue

            if len(articles) >= max_articles:
                break

            # Find the best keyword for this intent (highest volume)
            valid_keywords = [k for k in keywords if k.volume and k.volume >= self.MIN_VOLUME_FOR_ARTICLE]
            if not valid_keywords:
                continue

            best_keyword = max(valid_keywords, key=lambda k: k.volume or 0)

            # Create article for this intent
            article = ArticlePlan(
                title=self._generate_title(best_keyword, intent),
                target_keyword=best_keyword,
                sub_keywords=[k for k in keywords if k != best_keyword][:3],
                intent=intent,
                word_count=self._estimate_word_count(best_keyword.kd),
                is_primary=False
            )
            articles.append(article)
            covered_intents.add(intent)

        return articles

    def _estimate_word_count(self, kd: Optional[int]) -> int:
        """
        Estimate word count based on keyword difficulty.

        Higher KD = more competitive = longer content needed.
        """
        if kd is None:
            return 2000  # Default

        # KD-based word count estimation
        if kd < 20:
            return 1200  # Low competition: shorter, focused
        elif kd < 40:
            return 1800  # Medium-low: moderate depth
        elif kd < 60:
            return 2500  # Medium: comprehensive
        elif kd < 80:
            return 3500  # High competition: in-depth
        else:
            return 4500  # Very high: ultimate guides
