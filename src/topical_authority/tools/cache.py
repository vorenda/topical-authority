"""SQLite-based cache for API responses to minimize API calls"""

import sqlite3
import json
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Any
from contextlib import contextmanager


class APICache:
    """SQLite-based cache for API responses"""

    def __init__(self, db_path: str = ".cache/api_cache.db", ttl_hours: int = 24):
        """
        Initialize the cache.

        Args:
            db_path: Path to SQLite database file
            ttl_hours: Time-to-live for cached entries in hours
        """
        self.db_path = Path(db_path)
        self.ttl_hours = ttl_hours
        self._init_db()

    def _init_db(self) -> None:
        """Initialize the database schema"""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._get_connection() as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS cache (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    source TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    expires_at TIMESTAMP
                )
            ''')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_expires ON cache(expires_at)')

    @contextmanager
    def _get_connection(self):
        """Context manager for database connections"""
        conn = sqlite3.connect(str(self.db_path))
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _make_key(source: str, identifier: str) -> str:
        """Generate a cache key from source and identifier"""
        raw = f"{source}:{identifier}"
        return hashlib.sha256(raw.encode()).hexdigest()[:32]

    def get(self, source: str, identifier: str) -> Optional[Any]:
        """
        Get cached value if exists and not expired.

        Args:
            source: API source (e.g., "dataforseo", "jina")
            identifier: Unique identifier (e.g., keyword, URL)

        Returns:
            Cached value or None if not found/expired
        """
        key = self._make_key(source, identifier)
        with self._get_connection() as conn:
            cursor = conn.execute(
                'SELECT value FROM cache WHERE key = ? AND expires_at > ?',
                (key, datetime.utcnow())
            )
            row = cursor.fetchone()
            if row:
                return json.loads(row[0])
        return None

    def set(self, source: str, identifier: str, value: Any, ttl_hours: Optional[int] = None) -> None:
        """
        Cache a value.

        Args:
            source: API source
            identifier: Unique identifier
            value: Value to cache (must be JSON serializable)
            ttl_hours: Optional custom TTL, uses default if not specified
        """
        key = self._make_key(source, identifier)
        ttl = ttl_hours if ttl_hours is not None else self.ttl_hours
        expires_at = datetime.utcnow() + timedelta(hours=ttl)

        with self._get_connection() as conn:
            conn.execute('''
                INSERT OR REPLACE INTO cache (key, value, source, expires_at)
                VALUES (?, ?, ?, ?)
            ''', (key, json.dumps(value), source, expires_at))

    def clear(self, source: Optional[str] = None) -> int:
        """
        Clear cached entries.

        Args:
            source: If provided, only clear entries from this source

        Returns:
            Number of entries cleared
        """
        with self._get_connection() as conn:
            if source:
                cursor = conn.execute('DELETE FROM cache WHERE source = ?', (source,))
            else:
                cursor = conn.execute('DELETE FROM cache')
            return cursor.rowcount

    def cleanup_expired(self) -> int:
        """Remove expired entries and return count"""
        with self._get_connection() as conn:
            cursor = conn.execute(
                'DELETE FROM cache WHERE expires_at < ?',
                (datetime.utcnow(),)
            )
            return cursor.rowcount

    def stats(self) -> dict:
        """Get cache statistics"""
        with self._get_connection() as conn:
            total = conn.execute('SELECT COUNT(*) FROM cache').fetchone()[0]
            by_source = dict(conn.execute(
                'SELECT source, COUNT(*) FROM cache GROUP BY source'
            ).fetchall())
            expired = conn.execute(
                'SELECT COUNT(*) FROM cache WHERE expires_at < ?',
                (datetime.utcnow(),)
            ).fetchone()[0]
        return {
            "total_entries": total,
            "by_source": by_source,
            "expired_entries": expired,
        }


# Singleton instance
_cache_instance: Optional[APICache] = None


def get_cache(db_path: str = ".cache/api_cache.db", ttl_hours: int = 24) -> APICache:
    """Get or create the global cache instance"""
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = APICache(db_path, ttl_hours)
    return _cache_instance
