"""Thread-safe in-memory TTL cache for summarized responses."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class CacheEntry:
    """Stored cache value with monotonic expiration time."""

    value: str
    expires_at: float


class MemoryTTLCache:
    """In-memory cache with per-entry TTL and process-local storage."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._items: dict[str, CacheEntry] = {}
        self._lock = threading.RLock()

    def get(self, key: str) -> str | None:
        """Return cached value or None when missing or expired."""
        now = self._clock()
        with self._lock:
            entry = self._items.get(key)
            if entry is None:
                return None
            if entry.expires_at <= now:
                self._items.pop(key, None)
                return None
            return entry.value

    def set(self, key: str, value: str, ttl_seconds: float) -> None:
        """Store value for ttl_seconds, which must be greater than zero."""
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be greater than zero")

        expires_at = self._clock() + ttl_seconds
        with self._lock:
            self._items[key] = CacheEntry(value=value, expires_at=expires_at)

    def clear(self) -> None:
        """Remove all entries from the cache."""
        with self._lock:
            self._items.clear()

    def __len__(self) -> int:
        """Return the number of non-expired entries."""
        now = self._clock()
        with self._lock:
            expired_keys = [
                key for key, entry in self._items.items() if entry.expires_at <= now
            ]
            for key in expired_keys:
                self._items.pop(key, None)
            return len(self._items)


def build_cache_key(
    message: str,
    model: str,
    temperature: float,
    system_prompt: str,
    prompt_version: str,
) -> str:
    """Build a stable SHA-256 cache key from summarization inputs."""
    payload = {
        "message": message,
        "model": model,
        "temperature": temperature,
        "system_prompt": system_prompt,
        "prompt_version": prompt_version,
    }
    serialized = json.dumps(
        payload,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
