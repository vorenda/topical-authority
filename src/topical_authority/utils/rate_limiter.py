"""Token bucket rate limiter for API calls"""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional

@dataclass
class RateLimiter:
    """Token bucket rate limiter for controlling API request rates"""

    requests_per_minute: int = 60
    _tokens: float = field(init=False)
    _last_update: float = field(init=False)
    _lock: asyncio.Lock = field(init=False, default_factory=asyncio.Lock)

    def __post_init__(self):
        self._tokens = float(self.requests_per_minute)
        self._last_update = time.monotonic()

    def _refill(self) -> None:
        """Refill tokens based on elapsed time"""
        now = time.monotonic()
        elapsed = now - self._last_update
        # Refill rate: requests_per_minute tokens per 60 seconds
        refill = elapsed * (self.requests_per_minute / 60.0)
        self._tokens = min(self.requests_per_minute, self._tokens + refill)
        self._last_update = now

    async def acquire(self, tokens: int = 1) -> None:
        """
        Acquire tokens, waiting if necessary.

        Args:
            tokens: Number of tokens to acquire (default 1)
        """
        async with self._lock:
            while True:
                self._refill()
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return
                # Calculate wait time
                needed = tokens - self._tokens
                wait_time = needed / (self.requests_per_minute / 60.0)
                await asyncio.sleep(wait_time)

    def try_acquire(self, tokens: int = 1) -> bool:
        """
        Try to acquire tokens without waiting.

        Returns:
            True if tokens acquired, False otherwise
        """
        self._refill()
        if self._tokens >= tokens:
            self._tokens -= tokens
            return True
        return False

    @property
    def available_tokens(self) -> float:
        """Get current available tokens"""
        self._refill()
        return self._tokens


class RateLimiterManager:
    """Manage rate limiters for multiple API sources"""

    def __init__(self):
        self._limiters: dict[str, RateLimiter] = {}

    def get_limiter(self, source: str, rpm: int = 60) -> RateLimiter:
        """
        Get or create a rate limiter for a source.

        Args:
            source: API source name (e.g., "dataforseo", "jina")
            rpm: Requests per minute limit

        Returns:
            RateLimiter instance for the source
        """
        if source not in self._limiters:
            self._limiters[source] = RateLimiter(requests_per_minute=rpm)
        return self._limiters[source]

    async def acquire(self, source: str, rpm: int = 60, tokens: int = 1) -> None:
        """Acquire tokens from a source's limiter"""
        limiter = self.get_limiter(source, rpm)
        await limiter.acquire(tokens)


# Singleton instance
_manager: Optional[RateLimiterManager] = None

def get_rate_limiter_manager() -> RateLimiterManager:
    """Get the global rate limiter manager"""
    global _manager
    if _manager is None:
        _manager = RateLimiterManager()
    return _manager
