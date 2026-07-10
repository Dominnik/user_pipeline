"""Tests for the OpenAI-compatible LLM client."""

from __future__ import annotations

import logging
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr

from config.settings import Settings
from llm.client import LLMClient
from llm.errors import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMError,
    LLMRateLimitError,
    LLMResponseFormatError,
    LLMUnavailableError,
)
from llm.prompt_builder import build_prompt

BASE_URL = "https://llm.example.test"
CHAT_URL = f"{BASE_URL}/v1/chat/completions"


class SleepRecorder:
    """Async sleep replacement that records delays without waiting."""

    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)


def make_settings(**overrides: Any) -> Settings:
    params = {
        "llm_base_url": BASE_URL,
        "llm_api_key": SecretStr("test-api-key"),
        "llm_model": "test-model",
        "llm_temperature": 0.2,
        "llm_timeout_seconds": 3.0,
        "llm_max_attempts": 3,
        "llm_backoff_base_seconds": 0.5,
    }
    params.update(overrides)
    return Settings(**params)


def success_response(content: str = "Short summary.") -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": content}}]},
    )


def prompt():
    return build_prompt("Text to summarize.", "v1")


@pytest.mark.asyncio
@respx.mock
async def test_successful_response_returns_content() -> None:
    route = respx.post(CHAT_URL).mock(return_value=success_response("Summary."))

    result = await LLMClient(make_settings()).generate(prompt(), "req-1")

    assert result == "Summary."
    assert route.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_request_is_sent_to_chat_completions_endpoint() -> None:
    route = respx.post(CHAT_URL).mock(return_value=success_response())

    await LLMClient(make_settings(llm_base_url=f"{BASE_URL}/")).generate(
        prompt(),
        "req-1",
    )

    assert route.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_request_body_contains_model_messages_and_temperature() -> None:
    route = respx.post(CHAT_URL).mock(return_value=success_response())
    payload = prompt()

    await LLMClient(make_settings()).generate(payload, "req-1")

    body = route.calls[0].request.content
    request_json = route.calls[0].request.read()
    assert body == request_json
    parsed = httpx.Request("POST", CHAT_URL, content=body)
    # httpx does not parse request JSON for us; use stdlib through response helper.
    import json

    data = json.loads(parsed.content)
    assert data["model"] == "test-model"
    assert data["messages"] == payload.messages
    assert data["temperature"] == 0.2


@pytest.mark.asyncio
@respx.mock
async def test_authorization_header_is_sent_but_not_logged(caplog) -> None:
    caplog.set_level(logging.INFO, logger="llm.client")
    route = respx.post(CHAT_URL).mock(return_value=success_response())

    await LLMClient(make_settings()).generate(prompt(), "req-1")

    assert route.calls[0].request.headers["Authorization"] == "Bearer test-api-key"
    assert "test-api-key" not in caplog.text
    assert "Authorization" not in caplog.text


@pytest.mark.asyncio
@respx.mock
async def test_timeout_is_passed_to_http_request() -> None:
    captured_timeout: dict[str, float] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_timeout.update(request.extensions["timeout"])
        return success_response()

    respx.post(CHAT_URL).mock(side_effect=handler)

    await LLMClient(make_settings(llm_timeout_seconds=7.0)).generate(prompt(), "req-1")

    assert set(captured_timeout.values()) == {7.0}


@pytest.mark.asyncio
@respx.mock
async def test_missing_configuration_raises_without_http_request() -> None:
    route = respx.post(CHAT_URL).mock(return_value=success_response())
    client = LLMClient(make_settings(llm_base_url=None))

    with pytest.raises(LLMConfigurationError) as exc_info:
        await client.generate(prompt(), "req-1")

    assert "test-api-key" not in str(exc_info.value)
    assert route.call_count == 0


@pytest.mark.asyncio
@respx.mock
async def test_invalid_json_raises_response_format_error_without_retry() -> None:
    route = respx.post(CHAT_URL).mock(return_value=httpx.Response(200, content=b"{"))

    with pytest.raises(LLMResponseFormatError):
        await LLMClient(make_settings()).generate(prompt(), "req-1")

    assert route.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_missing_choices_raises_response_format_error() -> None:
    respx.post(CHAT_URL).mock(return_value=httpx.Response(200, json={}))

    with pytest.raises(LLMResponseFormatError):
        await LLMClient(make_settings()).generate(prompt(), "req-1")


@pytest.mark.asyncio
@respx.mock
async def test_empty_choices_raises_response_format_error() -> None:
    respx.post(CHAT_URL).mock(return_value=httpx.Response(200, json={"choices": []}))

    with pytest.raises(LLMResponseFormatError):
        await LLMClient(make_settings()).generate(prompt(), "req-1")


@pytest.mark.asyncio
@respx.mock
async def test_missing_message_content_raises_response_format_error() -> None:
    respx.post(CHAT_URL).mock(return_value=httpx.Response(200, json={"choices": [{}]}))

    with pytest.raises(LLMResponseFormatError):
        await LLMClient(make_settings()).generate(prompt(), "req-1")


@pytest.mark.asyncio
@respx.mock
async def test_empty_content_raises_response_format_error() -> None:
    respx.post(CHAT_URL).mock(
        return_value=httpx.Response(
            200,
            json={"choices": [{"message": {"content": "   "}}]},
        )
    )

    with pytest.raises(LLMResponseFormatError):
        await LLMClient(make_settings()).generate(prompt(), "req-1")


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [400, 404])
@respx.mock
async def test_non_retryable_4xx_does_not_retry(status_code: int) -> None:
    route = respx.post(CHAT_URL).mock(return_value=httpx.Response(status_code))
    sleep = SleepRecorder()

    with pytest.raises(LLMError):
        await LLMClient(make_settings(), sleep=sleep).generate(prompt(), "req-1")

    assert route.call_count == 1
    assert sleep.delays == []


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [401, 403])
@respx.mock
async def test_authentication_errors_do_not_retry(status_code: int) -> None:
    route = respx.post(CHAT_URL).mock(return_value=httpx.Response(status_code))
    sleep = SleepRecorder()

    with pytest.raises(LLMAuthenticationError):
        await LLMClient(make_settings(), sleep=sleep).generate(prompt(), "req-1")

    assert route.call_count == 1
    assert sleep.delays == []


@pytest.mark.asyncio
@respx.mock
async def test_http_429_retries_and_can_succeed() -> None:
    route = respx.post(CHAT_URL).mock(
        side_effect=[httpx.Response(429), success_response("Recovered.")]
    )
    sleep = SleepRecorder()

    result = await LLMClient(make_settings(), sleep=sleep).generate(prompt(), "req-1")

    assert result == "Recovered."
    assert route.call_count == 2
    assert sleep.delays == [0.5]


@pytest.mark.asyncio
@respx.mock
async def test_http_429_after_attempts_raises_rate_limit() -> None:
    route = respx.post(CHAT_URL).mock(
        side_effect=[httpx.Response(429), httpx.Response(429), httpx.Response(429)]
    )

    with pytest.raises(LLMRateLimitError):
        await LLMClient(make_settings()).generate(prompt(), "req-1")

    assert route.call_count == 3


@pytest.mark.asyncio
@respx.mock
async def test_http_500_retries_and_can_succeed() -> None:
    route = respx.post(CHAT_URL).mock(
        side_effect=[httpx.Response(500), success_response("Recovered.")]
    )
    sleep = SleepRecorder()

    result = await LLMClient(make_settings(), sleep=sleep).generate(prompt(), "req-1")

    assert result == "Recovered."
    assert route.call_count == 2
    assert sleep.delays == [0.5]


@pytest.mark.asyncio
@respx.mock
async def test_http_503_after_attempts_raises_unavailable() -> None:
    route = respx.post(CHAT_URL).mock(
        side_effect=[httpx.Response(503), httpx.Response(503), httpx.Response(503)]
    )

    with pytest.raises(LLMUnavailableError):
        await LLMClient(make_settings()).generate(prompt(), "req-1")

    assert route.call_count == 3


@pytest.mark.asyncio
@respx.mock
async def test_timeout_exception_retries() -> None:
    route = respx.post(CHAT_URL).mock(
        side_effect=[httpx.TimeoutException("timeout"), success_response("Recovered.")]
    )
    sleep = SleepRecorder()

    result = await LLMClient(make_settings(), sleep=sleep).generate(prompt(), "req-1")

    assert result == "Recovered."
    assert route.call_count == 2
    assert sleep.delays == [0.5]


@pytest.mark.asyncio
@respx.mock
async def test_connect_error_retries() -> None:
    route = respx.post(CHAT_URL).mock(
        side_effect=[httpx.ConnectError("connect failed"), success_response("Recovered.")]
    )
    sleep = SleepRecorder()

    result = await LLMClient(make_settings(), sleep=sleep).generate(prompt(), "req-1")

    assert result == "Recovered."
    assert route.call_count == 2
    assert sleep.delays == [0.5]


@pytest.mark.asyncio
@respx.mock
async def test_total_number_of_calls_equals_max_attempts() -> None:
    route = respx.post(CHAT_URL).mock(
        side_effect=[httpx.Response(503), httpx.Response(503)]
    )

    with pytest.raises(LLMUnavailableError):
        await LLMClient(make_settings(llm_max_attempts=2)).generate(prompt(), "req-1")

    assert route.call_count == 2


@pytest.mark.asyncio
@respx.mock
async def test_sleep_is_called_only_between_attempts() -> None:
    respx.post(CHAT_URL).mock(
        side_effect=[httpx.Response(503), httpx.Response(503), httpx.Response(503)]
    )
    sleep = SleepRecorder()

    with pytest.raises(LLMUnavailableError):
        await LLMClient(make_settings(), sleep=sleep).generate(prompt(), "req-1")

    assert sleep.delays == [0.5, 1.0]


@pytest.mark.asyncio
@respx.mock
async def test_exponential_backoff_delays_are_used() -> None:
    respx.post(CHAT_URL).mock(
        side_effect=[httpx.Response(503), httpx.Response(503), success_response()]
    )
    sleep = SleepRecorder()

    await LLMClient(
        make_settings(llm_backoff_base_seconds=0.25),
        sleep=sleep,
    ).generate(prompt(), "req-1")

    assert sleep.delays == [0.25, 0.5]


@pytest.mark.asyncio
@respx.mock
async def test_sleep_is_not_called_after_first_success() -> None:
    respx.post(CHAT_URL).mock(return_value=success_response())
    sleep = SleepRecorder()

    await LLMClient(make_settings(), sleep=sleep).generate(prompt(), "req-1")

    assert sleep.delays == []


@pytest.mark.asyncio
async def test_external_async_client_is_not_closed_by_client_close() -> None:
    external = httpx.AsyncClient()
    client = LLMClient(make_settings(), http_client=external)

    await client.close()

    assert external.is_closed is False
    await external.aclose()


@pytest.mark.asyncio
async def test_internal_async_client_is_closed_by_client_close() -> None:
    client = LLMClient(make_settings())

    await client.close()

    assert client._http_client.is_closed is True
