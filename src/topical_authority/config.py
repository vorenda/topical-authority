"""Configuration management using Pydantic Settings.

This module provides centralized configuration for the topical authority application.
All environment variables are loaded and validated using Pydantic Settings.
"""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Find the project root (where .env file is located)
_PROJECT_ROOT = Path(__file__).parent.parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    This class uses Pydantic Settings to automatically load and validate
    environment variables from a .env file or system environment.

    Attributes:
        anthropic_api_key: Required API key for Claude/Anthropic services
        jina_api_key: Optional API key for JinaAI content extraction
        dataforseo_login: DataForSEO login username
        dataforseo_password: DataForSEO password
        default_clusters: Default number of topic clusters (3-30)
        cache_ttl_hours: Cache time-to-live in hours
        output_dir: Directory for output files
        dataforseo_rpm: DataForSEO API rate limit (requests per minute)
    """

    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )

    # API Keys (using SecretStr for sensitive data)
    anthropic_api_key: SecretStr = Field(
        ...,
        description="Anthropic API key for Claude"
    )
    jina_api_key: Optional[SecretStr] = Field(
        None,
        description="JinaAI API key for content extraction"
    )

    # DataForSEO credentials (SEO data source)
    dataforseo_login: Optional[str] = Field(
        None,
        description="DataForSEO login"
    )
    dataforseo_password: Optional[SecretStr] = Field(
        None,
        description="DataForSEO password"
    )

    # Application settings
    default_clusters: int = Field(
        default=10,
        ge=3,
        le=30,
        description="Default number of clusters"
    )
    cache_ttl_hours: int = Field(
        default=24,
        ge=1,
        description="Cache TTL in hours"
    )
    output_dir: str = Field(
        default="./output",
        description="Default output directory"
    )

    # Rate limiting
    dataforseo_rpm: int = Field(
        default=60,
        description="DataForSEO requests per minute"
    )

    # Location settings (US-only)
    target_country: str = Field(
        default="us",
        description="Target country code (us only)"
    )
    target_location_code: int = Field(
        default=2840,
        description="DataForSEO location code (2840 = United States)"
    )
    target_language: str = Field(
        default="en",
        description="Target language code"
    )


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance.

    This function uses lru_cache to ensure only one Settings instance
    is created during the application lifetime, improving performance
    and ensuring consistency.

    Returns:
        Settings: The application settings instance
    """
    return Settings()
