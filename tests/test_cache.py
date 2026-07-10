"""Tests for in-memory cache behavior."""

import pytest

from cache.memory_cache import MemoryTTLCache, build_cache_key


class FakeClock:
    """Controllable monotonic clock for TTL tests."""

    def __init__(self) -> None:
        self.value = 0.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


def test_cache_set_and_get() -> None:
    cache = MemoryTTLCache()

    cache.set("key", "value", ttl_seconds=10)

    assert cache.get("key") == "value"


def test_cache_hit_before_ttl_expires() -> None:
    clock = FakeClock()
    cache = MemoryTTLCache(clock=clock)

    cache.set("key", "value", ttl_seconds=10)
    clock.advance(9)

    assert cache.get("key") == "value"


def test_cache_miss_for_unknown_key() -> None:
    cache = MemoryTTLCache()

    assert cache.get("missing") is None


def test_cache_removes_entry_after_ttl() -> None:
    clock = FakeClock()
    cache = MemoryTTLCache(clock=clock)

    cache.set("key", "value", ttl_seconds=10)
    clock.advance(10.1)

    assert cache.get("key") is None
    assert len(cache) == 0


def test_cache_clear() -> None:
    cache = MemoryTTLCache()
    cache.set("key", "value", ttl_seconds=10)

    cache.clear()

    assert cache.get("key") is None
    assert len(cache) == 0


def test_cache_len_counts_non_expired_entries() -> None:
    clock = FakeClock()
    cache = MemoryTTLCache(clock=clock)

    cache.set("fresh", "value", ttl_seconds=10)
    cache.set("expired", "value", ttl_seconds=1)
    clock.advance(2)

    assert len(cache) == 1


@pytest.mark.parametrize("ttl", [0, -1, -0.1])
def test_cache_rejects_non_positive_ttl(ttl: float) -> None:
    cache = MemoryTTLCache()

    with pytest.raises(ValueError, match="ttl_seconds must be greater than zero"):
        cache.set("key", "value", ttl_seconds=ttl)


def test_cache_overwrites_existing_key() -> None:
    cache = MemoryTTLCache()

    cache.set("key", "old", ttl_seconds=10)
    cache.set("key", "new", ttl_seconds=10)

    assert cache.get("key") == "new"
    assert len(cache) == 1


def _cache_key(**overrides: object) -> str:
    params = {
        "message": "Message",
        "model": "model-a",
        "temperature": 0.2,
        "system_prompt": "System",
        "prompt_version": "v1",
    }
    params.update(overrides)
    return build_cache_key(**params)


def test_cache_key_is_stable_for_same_parameters() -> None:
    assert _cache_key() == _cache_key()


def test_cache_key_changes_when_message_changes() -> None:
    assert _cache_key() != _cache_key(message="Other message")


def test_cache_key_changes_when_model_changes() -> None:
    assert _cache_key() != _cache_key(model="model-b")


def test_cache_key_changes_when_temperature_changes() -> None:
    assert _cache_key() != _cache_key(temperature=0.7)


def test_cache_key_changes_when_system_prompt_changes() -> None:
    assert _cache_key() != _cache_key(system_prompt="Other system")


def test_cache_key_changes_when_prompt_version_changes() -> None:
    assert _cache_key() != _cache_key(prompt_version="v2")
