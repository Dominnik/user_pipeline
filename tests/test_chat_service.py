"""Tests for the chat business pipeline."""

from __future__ import annotations

import logging
from typing import Any

import pytest
from pydantic import SecretStr

from cache.memory_cache import MemoryTTLCache
from config.settings import Settings
from llm.errors import (
    InvalidLLMResponseError,
    LLMConfigurationError,
    LLMResponseFormatError,
    LLMUnavailableError,
)
from services.chat_service import ChatService


class FakeLLMClient:
    """Fake LLM client that returns configured responses or raises errors."""

    def __init__(self, *responses: Any) -> None:
        self.responses = list(responses) or ["Summary."]
        self.calls = 0

    async def generate(self, prompt, request_id: str) -> str:
        self.calls += 1
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class BrokenGetCache(MemoryTTLCache):
    def get(self, key: str) -> str | None:
        raise RuntimeError("cache get failed")


class BrokenSetCache(MemoryTTLCache):
    def set(self, key: str, value: str, ttl_seconds: float) -> None:
        raise RuntimeError("cache set failed")


def make_settings(**overrides: Any) -> Settings:
    params = {
        "llm_base_url": "https://llm.example.test",
        "llm_api_key": SecretStr("test-api-key"),
        "llm_model": "model-a",
        "llm_temperature": 0.2,
        "prompt_version": "v1",
        "cache_ttl_seconds": 600,
    }
    params.update(overrides)
    return Settings(**params)


def make_service(
    *,
    settings: Settings | None = None,
    llm_client: FakeLLMClient | None = None,
    cache: MemoryTTLCache | None = None,
) -> tuple[ChatService, FakeLLMClient, MemoryTTLCache]:
    fake_llm = llm_client or FakeLLMClient("  Summary.  ")
    memory_cache = cache or MemoryTTLCache()
    service = ChatService(
        settings=settings or make_settings(),
        llm_client=fake_llm,
        cache=memory_cache,
    )
    return service, fake_llm, memory_cache


@pytest.mark.asyncio
async def test_cache_miss_calls_llm() -> None:
    service, llm, _cache = make_service()

    await service.summarize("Text.", "req-1")

    assert llm.calls == 1


@pytest.mark.asyncio
async def test_cache_miss_calls_postprocessing() -> None:
    service, _llm, _cache = make_service(llm_client=FakeLLMClient("  Summary.  "))

    result = await service.summarize("Text.", "req-1")

    assert result.summary == "Summary."


@pytest.mark.asyncio
async def test_successful_result_is_saved_to_cache() -> None:
    service, _llm, cache = make_service()

    first = await service.summarize("Text.", "req-1")
    second = await service.summarize("Text.", "req-2")

    assert first.cached is False
    assert second.cached is True
    assert second.summary == "Summary."
    assert len(cache) == 1


@pytest.mark.asyncio
async def test_first_response_has_cached_false() -> None:
    service, _llm, _cache = make_service()

    result = await service.summarize("Text.", "req-1")

    assert result.cached is False


@pytest.mark.asyncio
async def test_repeated_identical_request_has_cached_true() -> None:
    service, _llm, _cache = make_service()

    await service.summarize("Text.", "req-1")
    result = await service.summarize("Text.", "req-2")

    assert result.cached is True


@pytest.mark.asyncio
async def test_repeated_request_calls_llm_only_once() -> None:
    service, llm, _cache = make_service()

    await service.summarize("Text.", "req-1")
    await service.summarize("Text.", "req-2")

    assert llm.calls == 1


@pytest.mark.asyncio
async def test_changed_message_calls_llm_again() -> None:
    service, llm, _cache = make_service(llm_client=FakeLLMClient("One.", "Two."))

    await service.summarize("Text one.", "req-1")
    await service.summarize("Text two.", "req-2")

    assert llm.calls == 2


@pytest.mark.asyncio
async def test_changed_model_uses_different_cache_key() -> None:
    cache = MemoryTTLCache()
    first, llm_one, _ = make_service(settings=make_settings(llm_model="model-a"), cache=cache)
    second, llm_two, _ = make_service(settings=make_settings(llm_model="model-b"), cache=cache)

    await first.summarize("Text.", "req-1")
    await second.summarize("Text.", "req-2")

    assert llm_one.calls == 1
    assert llm_two.calls == 1


@pytest.mark.asyncio
async def test_changed_temperature_uses_different_cache_key() -> None:
    cache = MemoryTTLCache()
    first, llm_one, _ = make_service(settings=make_settings(llm_temperature=0.2), cache=cache)
    second, llm_two, _ = make_service(settings=make_settings(llm_temperature=0.7), cache=cache)

    await first.summarize("Text.", "req-1")
    await second.summarize("Text.", "req-2")

    assert llm_one.calls == 1
    assert llm_two.calls == 1


@pytest.mark.asyncio
async def test_changed_prompt_version_uses_different_cache_key() -> None:
    cache = MemoryTTLCache()
    first, llm_one, _ = make_service(settings=make_settings(prompt_version="v1"), cache=cache)
    second, llm_two, _ = make_service(settings=make_settings(prompt_version="v2"), cache=cache)

    await first.summarize("Text.", "req-1")
    await second.summarize("Text.", "req-2")

    assert llm_one.calls == 1
    assert llm_two.calls == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [
        LLMConfigurationError("missing config"),
        LLMUnavailableError("unavailable"),
        LLMResponseFormatError("bad response"),
    ],
)
async def test_llm_errors_are_propagated(error: Exception) -> None:
    service, _llm, _cache = make_service(llm_client=FakeLLMClient(error))

    with pytest.raises(type(error)):
        await service.summarize("Text.", "req-1")


@pytest.mark.asyncio
async def test_invalid_llm_response_is_not_cached() -> None:
    llm = FakeLLMClient(InvalidLLMResponseError("empty"), "Valid summary.")
    service, _llm, cache = make_service(llm_client=llm)

    with pytest.raises(InvalidLLMResponseError):
        await service.summarize("Text.", "req-1")
    result = await service.summarize("Text.", "req-2")

    assert result.cached is False
    assert result.summary == "Valid summary."
    assert llm.calls == 2
    assert len(cache) == 1


@pytest.mark.asyncio
async def test_fallback_errors_are_not_cached() -> None:
    llm = FakeLLMClient(LLMUnavailableError("temporary"), "Valid summary.")
    service, _llm, cache = make_service(llm_client=llm)

    with pytest.raises(LLMUnavailableError):
        await service.summarize("Text.", "req-1")
    result = await service.summarize("Text.", "req-2")

    assert result.cached is False
    assert llm.calls == 2
    assert len(cache) == 1


@pytest.mark.asyncio
async def test_cache_get_exception_does_not_break_llm_call() -> None:
    service, llm, _cache = make_service(cache=BrokenGetCache())

    result = await service.summarize("Text.", "req-1")

    assert result.summary == "Summary."
    assert result.cached is False
    assert llm.calls == 1


@pytest.mark.asyncio
async def test_cache_set_exception_does_not_break_successful_response() -> None:
    service, llm, _cache = make_service(cache=BrokenSetCache())

    result = await service.summarize("Text.", "req-1")

    assert result.summary == "Summary."
    assert result.cached is False
    assert llm.calls == 1


@pytest.mark.asyncio
async def test_cache_hit_is_logged(caplog) -> None:
    caplog.set_level(logging.INFO, logger="services.chat_service")
    service, _llm, _cache = make_service()

    await service.summarize("Text.", "req-1")
    await service.summarize("Text.", "req-2")

    assert "cache_hit" in caplog.text


@pytest.mark.asyncio
async def test_cache_miss_is_logged(caplog) -> None:
    caplog.set_level(logging.INFO, logger="services.chat_service")
    service, _llm, _cache = make_service()

    await service.summarize("Text.", "req-1")

    assert "cache_miss" in caplog.text


@pytest.mark.asyncio
async def test_api_key_is_not_logged(caplog) -> None:
    caplog.set_level(logging.INFO)
    service, _llm, _cache = make_service()

    await service.summarize("Text.", "req-1")

    assert "test-api-key" not in caplog.text
    assert "Authorization" not in caplog.text
