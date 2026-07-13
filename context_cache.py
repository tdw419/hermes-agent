#!/usr/bin/env python3
"""
Context Cache - Efficient prompt caching with TTL and invalidation.
Part of Eager Hermes Architecture Phase 5: Context Compaction Engine.
"""

import hashlib
import json
import logging
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, Optional, TypedDict

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
STATE_DIR = Path.home() / ".hermes" / "eager-state"
CACHE_DIR = STATE_DIR / "context_cache"
CACHE_METADATA_FILE = CACHE_DIR / "cache_metadata.json"
DEFAULT_CACHE_LIFE_MINUTES = 30
MAX_CACHE_SIZE_MB = 100
MAX_CACHE_ENTRIES = 1000


class CacheEntry(TypedDict):
    """A cached context entry."""
    key: str
    content_hash: str
    size_bytes: int
    created_at: str
    expires_at: str
    last_accessed: str
    access_count: int
    metadata: Dict[str, Any]


class CacheStats(TypedDict):
    """Cache statistics."""
    total_entries: int
    total_size_bytes: int
    hit_count: int
    miss_count: int
    hit_rate: float
    expired_entries: int
    oldest_entry: Optional[str]
    newest_entry: Optional[str]


class ContextCache:
    """Manages context caching with TTL and automatic cleanup."""

    def __init__(
        self,
        cache_life_minutes: int = DEFAULT_CACHE_LIFE_MINUTES,
        max_size_mb: int = MAX_CACHE_SIZE_MB,
        max_entries: int = MAX_CACHE_ENTRIES
    ):
        """
        Initialize the ContextCache.

        Args:
            cache_life_minutes: Cache entry lifetime in minutes
            max_size_mb: Maximum cache size in megabytes
            max_entries: Maximum number of cache entries
        """
        self.cache_life_minutes = cache_life_minutes
        self.max_size_bytes = max_size_mb * 1024 * 1024
        self.max_entries = max_entries
        self.cache: Dict[str, CacheEntry] = {}
        self.hit_count = 0
        self.miss_count = 0

        # Initialize cache directory
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

        # Load existing cache
        self._load_cache()

    def _load_cache(self) -> None:
        """Load cache metadata from disk."""
        if not CACHE_METADATA_FILE.exists():
            return

        try:
            content = CACHE_METADATA_FILE.read_text()
            data = json.loads(content)

            self.cache = data.get("entries", {})
            self.hit_count = data.get("hit_count", 0)
            self.miss_count = data.get("miss_count", 0)

            logger.info(f"Loaded {len(self.cache)} cache entries")

        except Exception as e:
            logger.error(f"Failed to load cache metadata: {e}")
            self.cache = {}

    def _save_cache(self) -> None:
        """Save cache metadata to disk."""
        try:
            data = {
                "entries": self.cache,
                "hit_count": self.hit_count,
                "miss_count": self.miss_count,
                "last_saved": datetime.now(timezone.utc).isoformat()
            }
            CACHE_METADATA_FILE.write_text(json.dumps(data, indent=2))
        except Exception as e:
            logger.error(f"Failed to save cache metadata: {e}")

    def _generate_key(self, context: str, metadata: Optional[Dict] = None) -> str:
        """
        Generate a cache key from context and metadata.

        Args:
            context: Context string to cache
            metadata: Optional metadata that affects cache key

        Returns:
            Cache key string
        """
        # Create hash of context
        context_hash = hashlib.sha256(context.encode()).hexdigest()

        # Add metadata to key if provided
        if metadata:
            metadata_str = json.dumps(metadata, sort_keys=True)
            metadata_hash = hashlib.sha256(metadata_str.encode()).hexdigest()[:8]
            return f"{context_hash[:16]}_{metadata_hash}"

        return context_hash[:16]

    def _get_cache_file(self, key: str) -> Path:
        """Get file path for a cache entry."""
        return CACHE_DIR / f"{key}.json"

    def _is_expired(self, entry: CacheEntry) -> bool:
        """Check if a cache entry has expired."""
        try:
            expires_at = datetime.fromisoformat(entry["expires_at"].replace('Z', '+00:00'))
            return datetime.now(timezone.utc) > expires_at
        except Exception:
            return True

    def _cleanup_expired(self) -> int:
        """Remove expired entries from cache."""
        expired_keys = []

        for key, entry in self.cache.items():
            if self._is_expired(entry):
                expired_keys.append(key)

        for key in expired_keys:
            self._remove_entry(key)

        if expired_keys:
            logger.info(f"Cleaned up {len(expired_keys)} expired entries")

        return len(expired_keys)

    def _enforce_size_limits(self) -> None:
        """Enforce cache size limits by removing least-recently-used entries."""
        # Sort entries by last accessed time
        sorted_entries = sorted(
            self.cache.items(),
            key=lambda x: x[1]["last_accessed"]
        )

        # Remove entries until under limits
        total_size = sum(e["size_bytes"] for e in self.cache.values())

        while (len(self.cache) > self.max_entries or
               total_size > self.max_size_bytes) and sorted_entries:

            key, entry = sorted_entries.pop(0)

            if key in self.cache:
                total_size -= entry["size_bytes"]
                self._remove_entry(key)
                logger.info(f"Removed entry {key} to enforce size limits")

    def _remove_entry(self, key: str) -> None:
        """Remove a cache entry."""
        if key in self.cache:
            # Delete cache file
            cache_file = self._get_cache_file(key)
            if cache_file.exists():
                try:
                    cache_file.unlink()
                except Exception as e:
                    logger.error(f"Failed to delete cache file {cache_file}: {e}")

            # Remove from metadata
            del self.cache[key]

    def cache_context(
        self,
        context: str,
        metadata: Optional[Dict] = None,
        custom_ttl_minutes: Optional[int] = None
    ) -> str:
        """
        Cache a context string with optional metadata.

        Args:
            context: Context string to cache
            metadata: Optional metadata (e.g., task type, provider)
            custom_ttl_minutes: Custom TTL override

        Returns:
            Cache key for the cached entry
        """
        key = self._generate_key(context, metadata)
        cache_file = self._get_cache_file(key)

        # Check if already cached and not expired
        if key in self.cache:
            entry = self.cache[key]
            if not self._is_expired(entry):
                logger.info(f"Context already cached (key: {key})")
                return key

        # Create new entry
        now = datetime.now(timezone.utc)
        ttl_minutes = custom_ttl_minutes or self.cache_life_minutes
        expires_at = now + timedelta(minutes=ttl_minutes)

        context_data = {
            "context": context,
            "metadata": metadata or {}
        }

        # Write to file
        cache_file.write_text(json.dumps(context_data))
        size_bytes = cache_file.stat().st_size

        # Create entry metadata
        entry: CacheEntry = {
            "key": key,
            "content_hash": hashlib.sha256(context.encode()).hexdigest(),
            "size_bytes": size_bytes,
            "created_at": now.isoformat().replace('+00:00', 'Z'),
            "expires_at": expires_at.isoformat().replace('+00:00', 'Z'),
            "last_accessed": now.isoformat().replace('+00:00', 'Z'),
            "access_count": 0,
            "metadata": metadata or {}
        }

        self.cache[key] = entry

        # Enforce limits
        self._enforce_size_limits()

        # Save metadata
        self._save_cache()

        logger.info(f"Cached context (key: {key}, size: {size_bytes} bytes, TTL: {ttl_minutes}m)")

        return key

    def get_cached_context(self, key: str) -> Optional[str]:
        """
        Retrieve cached context by key.

        Args:
            key: Cache key

        Returns:
            Cached context string or None if not found/expired
        """
        if key not in self.cache:
            self.miss_count += 1
            return None

        entry = self.cache[key]

        # Check if expired
        if self._is_expired(entry):
            logger.info(f"Cache entry expired (key: {key})")
            self._remove_entry(key)
            self._save_cache()
            self.miss_count += 1
            return None

        # Update access statistics
        entry["last_accessed"] = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        entry["access_count"] += 1
        self.hit_count += 1

        # Load from file
        cache_file = self._get_cache_file(key)
        try:
            data = json.loads(cache_file.read_text())
            return data.get("context")
        except Exception as e:
            logger.error(f"Failed to load cached context: {e}")
            self._remove_entry(key)
            self._save_cache()
            self.miss_count += 1
            return None

    def find_by_metadata(self, metadata_filter: Dict[str, Any]) -> Optional[str]:
        """
        Find cached context matching metadata criteria.

        Args:
            metadata_filter: Dict of key-value pairs to match

        Returns:
            Context string or None if no match found
        """
        for key, entry in self.cache.items():
            # Check if expired
            if self._is_expired(entry):
                continue

            # Check metadata match
            entry_metadata = entry.get("metadata", {})
            match = all(
                entry_metadata.get(k) == v
                for k, v in metadata_filter.items()
            )

            if match:
                return self.get_cached_context(key)

        return None

    def invalidate(self, key: str) -> bool:
        """
        Invalidate a specific cache entry.

        Args:
            key: Cache key to invalidate

        Returns:
            True if entry was removed
        """
        if key in self.cache:
            self._remove_entry(key)
            self._save_cache()
            logger.info(f"Invalidated cache entry: {key}")
            return True
        return False

    def clear_all(self) -> int:
        """Clear all cache entries and return count cleared."""
        count = len(self.cache)
        self.cache.clear()
        self.hit_count = 0
        self.miss_count = 0

        # Delete all cache files
        for cache_file in CACHE_DIR.glob("*.json"):
            if cache_file != CACHE_METADATA_FILE:
                try:
                    cache_file.unlink()
                except Exception as e:
                    logger.error(f"Failed to delete {cache_file}: {e}")

        self._save_cache()
        logger.info(f"Cleared {count} cache entries")

        return count

    def get_stats(self) -> CacheStats:
        """
        Get cache statistics.

        Returns:
            CacheStats dict with current metrics
        """
        if not self.cache:
            return {
                "total_entries": 0,
                "total_size_bytes": 0,
                "hit_count": self.hit_count,
                "miss_count": self.miss_count,
                "hit_rate": 0.0,
                "expired_entries": 0,
                "oldest_entry": None,
                "newest_entry": None
            }

        total_size = sum(e["size_bytes"] for e in self.cache.values())
        expired_count = sum(1 for e in self.cache.values() if self._is_expired(e))

        # Find oldest and newest entries
        sorted_by_created = sorted(
            self.cache.items(),
            key=lambda x: x[1]["created_at"]
        )

        oldest = sorted_by_created[0][0] if sorted_by_created else None
        newest = sorted_by_created[-1][0] if sorted_by_created else None

        total_requests = self.hit_count + self.miss_count
        hit_rate = (self.hit_count / total_requests) if total_requests > 0 else 0.0

        return {
            "total_entries": len(self.cache),
            "total_size_bytes": total_size,
            "hit_count": self.hit_count,
            "miss_count": self.miss_count,
            "hit_rate": hit_rate,
            "expired_entries": expired_count,
            "oldest_entry": oldest,
            "newest_entry": newest
        }

    def cleanup(self) -> Dict[str, int]:
        """
        Perform cache cleanup: remove expired entries and enforce limits.

        Returns:
            Dict with cleanup statistics
        """
        expired_removed = self._cleanup_expired()

        initial_count = len(self.cache)
        self._enforce_size_limits()
        limit_removed = initial_count - len(self.cache) - expired_removed

        self._save_cache()

        return {
            "expired_removed": expired_removed,
            "limit_removed": limit_removed,
            "total_removed": expired_removed + limit_removed
        }


def main():
    """CLI interface for Context Cache."""
    import argparse

    parser = argparse.ArgumentParser(description="Context Cache CLI")
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # cache command
    cache_parser = subparsers.add_parser('cache', help='Cache a context')
    cache_parser.add_argument('context', help='Context string to cache')
    cache_parser.add_argument('--metadata', help='JSON metadata string')
    cache_parser.add_argument('--ttl', type=int, help='Custom TTL in minutes')

    # get command
    get_parser = subparsers.add_parser('get', help='Get cached context')
    get_parser.add_argument('key', help='Cache key')

    # find command
    find_parser = subparsers.add_parser('find', help='Find by metadata')
    find_parser.add_argument('metadata', help='JSON metadata filter')

    # invalidate command
    invalidate_parser = subparsers.add_parser('invalidate', help='Invalidate cache entry')
    invalidate_parser.add_argument('key', help='Cache key')

    # clear command
    clear_parser = subparsers.add_parser('clear', help='Clear all cache')

    # stats command
    stats_parser = subparsers.add_parser('stats', help='Get cache statistics')

    # cleanup command
    cleanup_parser = subparsers.add_parser('cleanup', help='Run cache cleanup')

    args = parser.parse_args()

    cache = ContextCache()

    if args.command == 'cache':
        metadata = json.loads(args.metadata) if args.metadata else None
        key = cache.cache_context(args.context, metadata, args.ttl)
        print(f"Cached with key: {key}")

    elif args.command == 'get':
        context = cache.get_cached_context(args.key)
        if context:
            print(f"Context: {context[:200]}...")
        else:
            print("Not found or expired")

    elif args.command == 'find':
        metadata_filter = json.loads(args.metadata)
        context = cache.find_by_metadata(metadata_filter)
        if context:
            print(f"Found: {context[:200]}...")
        else:
            print("No matching context found")

    elif args.command == 'invalidate':
        success = cache.invalidate(args.key)
        print(f"Invalidated: {success}")

    elif args.command == 'clear':
        count = cache.clear_all()
        print(f"Cleared {count} entries")

    elif args.command == 'stats':
        stats = cache.get_stats()
        print(json.dumps(stats, indent=2))

    elif args.command == 'cleanup':
        result = cache.cleanup()
        print(json.dumps(result, indent=2))

    else:
        parser.print_help()


if __name__ == "__main__":
    main()