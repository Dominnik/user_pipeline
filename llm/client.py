"""Async OpenAI-compatible LLM HTTP client."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from json import JSONDecodeError
from typing import Any

import httpx

from config.settings import Settings
from llm.errors import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMError,
    LLMRateLimitError,
    LLMResponseFormatError,
    LLMUnavailableError,
)
from llm.prompt_builder import PromptPayload

logger = logging.getLogger(__name__)

SleepFunc = Callable[[float], Awaitable[Any]]


class LLMClient:
    """OpenAI-compatible chat completions client with bounded retries."""

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
        sleep: SleepFunc = asyncio.sleep,
    ) -> None:
        self.settings = settings
        self._http_client = http_client or httpx.AsyncClient()
        self._owns_http_client = http_client is None
        self._sleep = sleep

    async def __aenter__(self) -> "LLMClient":
        return self

    async def __aexit__(self, *_exc_info: object) -> None:
        await self.close()

    async def close(self) -> None:
        """Close the internally owned HTTP client."""
        if self._owns_http_client:
            await self._http_client.aclose()

    async def generate(self, prompt: PromptPayload, request_id: str) -> str:
        """Call the configured LLM endpoint and return raw response content."""
        config = self._validate_config()
        url = self._chat_completions_url(config["base_url"])
        max_attempts = int(config["max_attempts"])
        started_at = time.perf_counter()

        self._log(
            "llm_request_started",
            request_id=request_id,
            max_attempts=max_attempts,
        )

        last_error: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            attempt_started_at = time.perf_counter()
            self._log(
                "llm_attempt_started",
                request_id=request_id,
                attempt=attempt,
                max_attempts=max_attempts,
            )

            try:
                response = await self._http_client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {config['api_key']}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": config["model"],
                        "messages": prompt.messages,
                        "temperature": config["temperature"],
                    },
                    timeout=config["timeout_seconds"],
                )
                self._raise_for_status(response)
                content = self._extract_content(response)
                self._log(
                    "llm_request_succeeded",
                    request_id=request_id,
                    attempt=attempt,
                    max_attempts=max_attempts,
                    duration_ms=self._elapsed_ms(started_at),
                    http_status=response.status_code,
                )
                return content
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = exc
                if not await self._handle_retryable_failure(
                    exc,
                    request_id=request_id,
                    attempt=attempt,
                    max_attempts=max_attempts,
                    started_at=attempt_started_at,
                ):
                    break
            except LLMRateLimitError as exc:
                last_error = exc
                if not await self._handle_retryable_failure(
                    exc,
                    request_id=request_id,
                    attempt=attempt,
                    max_attempts=max_attempts,
                    started_at=attempt_started_at,
                    http_status=429,
                ):
                    break
            except LLMUnavailableError as exc:
                last_error = exc
                if not await self._handle_retryable_failure(
                    exc,
                    request_id=request_id,
                    attempt=attempt,
                    max_attempts=max_attempts,
                    started_at=attempt_started_at,
                    http_status=getattr(exc, "http_status", None),
                ):
                    break
            except LLMError as exc:
                self._log(
                    "llm_request_failed",
                    request_id=request_id,
                    attempt=attempt,
                    max_attempts=max_attempts,
                    duration_ms=self._elapsed_ms(started_at),
                    error_type=type(exc).__name__,
                    http_status=getattr(exc, "http_status", None),
                )
                raise

        error = self._final_retryable_error(last_error)
        self._log(
            "llm_request_failed",
            request_id=request_id,
            max_attempts=max_attempts,
            duration_ms=self._elapsed_ms(started_at),
            error_type=type(error).__name__,
            http_status=getattr(error, "http_status", None),
        )
        raise error

    def _validate_config(self) -> dict[str, Any]:
        base_url = self.settings.llm_base_url
        api_key = self.settings.llm_api_key
        model = self.settings.llm_model

        if not base_url or not base_url.strip():
            raise LLMConfigurationError("LLM_BASE_URL is required")
        if api_key is None or not api_key.get_secret_value().strip():
            raise LLMConfigurationError("LLM_API_KEY is required")
        if not model or not model.strip():
            raise LLMConfigurationError("LLM_MODEL is required")
        if self.settings.llm_max_attempts < 1:
            raise LLMConfigurationError("LLM_MAX_ATTEMPTS must be at least 1")
        if self.settings.llm_timeout_seconds <= 0:
            raise LLMConfigurationError("LLM_TIMEOUT_SECONDS must be greater than 0")
        if self.settings.llm_backoff_base_seconds < 0:
            raise LLMConfigurationError(
                "LLM_BACKOFF_BASE_SECONDS must be greater than or equal to 0"
            )

        return {
            "base_url": base_url.strip(),
            "api_key": api_key.get_secret_value(),
            "model": model.strip(),
            "temperature": self.settings.llm_temperature,
            "timeout_seconds": self.settings.llm_timeout_seconds,
            "max_attempts": self.settings.llm_max_attempts,
            "backoff_base_seconds": self.settings.llm_backoff_base_seconds,
        }

    def _chat_completions_url(self, base_url: str) -> str:
        return f"{base_url.rstrip('/')}/v1/chat/completions"

    def _raise_for_status(self, response: httpx.Response) -> None:
        status_code = response.status_code
        if 200 <= status_code < 300:
            return

        if status_code in (401, 403):
            error = LLMAuthenticationError(
                f"LLM authentication failed with status {status_code}"
            )
            error.http_status = status_code
            raise error

        if status_code == 429:
            error = LLMRateLimitError("LLM rate limit exceeded")
            error.http_status = status_code
            raise error

        if 500 <= status_code <= 599:
            error = LLMUnavailableError(
                f"LLM service returned temporary status {status_code}"
            )
            error.http_status = status_code
            raise error

        error = LLMError(f"LLM request failed with status {status_code}")
        error.http_status = status_code
        raise error

    def _extract_content(self, response: httpx.Response) -> str:
        try:
            data = response.json()
        except (JSONDecodeError, ValueError) as exc:
            raise LLMResponseFormatError("LLM response body must be valid JSON") from exc

        if not isinstance(data, dict):
            raise LLMResponseFormatError("LLM response body must be a JSON object")

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMResponseFormatError("LLM response choices must be a non-empty list")

        first_choice = choices[0]
        if not isinstance(first_choice, dict):
            raise LLMResponseFormatError("LLM response choice must be an object")

        message = first_choice.get("message")
        if not isinstance(message, dict):
            raise LLMResponseFormatError("LLM response message must be an object")

        content = message.get("content")
        if not isinstance(content, str):
            raise LLMResponseFormatError("LLM response content must be a string")
        if not content.strip():
            raise LLMResponseFormatError("LLM response content must not be empty")

        return content

    async def _handle_retryable_failure(
        self,
        exc: Exception,
        *,
        request_id: str,
        attempt: int,
        max_attempts: int,
        started_at: float,
        http_status: int | None = None,
    ) -> bool:
        self._log(
            "llm_attempt_failed",
            request_id=request_id,
            attempt=attempt,
            max_attempts=max_attempts,
            duration_ms=self._elapsed_ms(started_at),
            error_type=type(exc).__name__,
            http_status=http_status,
        )

        if attempt >= max_attempts:
            return False

        delay = self.settings.llm_backoff_base_seconds * 2 ** (attempt - 1)
        self._log(
            "llm_retry_scheduled",
            request_id=request_id,
            attempt=attempt,
            max_attempts=max_attempts,
            error_type=type(exc).__name__,
            http_status=http_status,
        )
        await self._sleep(delay)
        return True

    def _final_retryable_error(self, error: Exception | None) -> LLMError:
        if isinstance(error, LLMRateLimitError):
            return error
        if isinstance(error, LLMUnavailableError):
            return error
        if isinstance(error, httpx.TimeoutException):
            return LLMUnavailableError("LLM request timed out")
        if isinstance(error, httpx.NetworkError):
            return LLMUnavailableError("LLM network error")
        return LLMUnavailableError("LLM service is temporarily unavailable")

    def _log(
        self,
        event_type: str,
        *,
        request_id: str,
        attempt: int | None = None,
        max_attempts: int | None = None,
        duration_ms: float | None = None,
        error_type: str | None = None,
        http_status: int | None = None,
    ) -> None:
        logger.info(
            event_type,
            extra={
                "event_type": event_type,
                "pipeline_stage": "llm",
                "request_id": request_id,
                "attempt": attempt,
                "max_attempts": max_attempts,
                "duration_ms": duration_ms,
                "error_type": error_type,
                "http_status": http_status,
            },
        )

    def _elapsed_ms(self, started_at: float) -> float:
        return round((time.perf_counter() - started_at) * 1000, 3)
