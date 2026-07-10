"""Chat business service orchestrating prompt, cache, LLM, and postprocessing."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from cache.memory_cache import MemoryTTLCache, build_cache_key
from config.settings import Settings
from llm.client import LLMClient
from llm.postprocessor import postprocess_response
from llm.prompt_builder import build_prompt
from observability.logging_config import describe_payload

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatResult:
    """Summarization result returned by the business layer."""

    summary: str
    cached: bool


class ChatService:
    """Execute the summarization pipeline without depending on FastAPI."""

    def __init__(
        self,
        settings: Settings,
        llm_client: LLMClient,
        cache: MemoryTTLCache,
    ) -> None:
        self.settings = settings
        self.llm_client = llm_client
        self.cache = cache

    async def summarize(self, message: str, request_id: str) -> ChatResult:
        """Summarize validated user text through prompt, cache, LLM, and cleanup."""
        pipeline_started_at = time.perf_counter()
        self._log("pipeline_started", request_id, pipeline_stage="pipeline")

        try:
            prompt_started_at = time.perf_counter()
            prompt = build_prompt(message, self.settings.prompt_version)
            self._log(
                "prompt_built",
                request_id,
                pipeline_stage="prompt",
                duration_ms=self._elapsed_ms(prompt_started_at),
                payload=prompt.user_prompt,
            )

            key = build_cache_key(
                message=message,
                model=self.settings.llm_model or "",
                temperature=self.settings.llm_temperature,
                system_prompt=prompt.system_prompt,
                prompt_version=prompt.prompt_version,
            )

            cache_started_at = time.perf_counter()
            try:
                cached_summary = self.cache.get(key)
            except Exception as exc:
                self._log(
                    "cache_read_failed",
                    request_id,
                    pipeline_stage="cache",
                    duration_ms=self._elapsed_ms(cache_started_at),
                    error_type=type(exc).__name__,
                )
                cached_summary = None

            if cached_summary is not None:
                self._log(
                    "cache_hit",
                    request_id,
                    pipeline_stage="cache",
                    duration_ms=self._elapsed_ms(cache_started_at),
                    cache_status="hit",
                )
                self._log(
                    "pipeline_completed",
                    request_id,
                    pipeline_stage="pipeline",
                    duration_ms=self._elapsed_ms(pipeline_started_at),
                )
                return ChatResult(summary=cached_summary, cached=True)

            self._log(
                "cache_miss",
                request_id,
                pipeline_stage="cache",
                duration_ms=self._elapsed_ms(cache_started_at),
                cache_status="miss",
            )

            llm_started_at = time.perf_counter()
            self._log("llm_stage_started", request_id, pipeline_stage="llm")
            raw_response = await self.llm_client.generate(prompt, request_id)
            self._log(
                "llm_stage_completed",
                request_id,
                pipeline_stage="llm",
                duration_ms=self._elapsed_ms(llm_started_at),
                payload=raw_response,
            )

            postprocess_started_at = time.perf_counter()
            self._log(
                "postprocessing_started",
                request_id,
                pipeline_stage="postprocessing",
            )
            summary = postprocess_response(raw_response)
            self._log(
                "postprocessing_completed",
                request_id,
                pipeline_stage="postprocessing",
                duration_ms=self._elapsed_ms(postprocess_started_at),
                payload=summary,
            )

            cache_write_started_at = time.perf_counter()
            try:
                self.cache.set(key, summary, self.settings.cache_ttl_seconds)
                self._log(
                    "cache_write_completed",
                    request_id,
                    pipeline_stage="cache",
                    duration_ms=self._elapsed_ms(cache_write_started_at),
                )
            except Exception as exc:
                self._log(
                    "cache_write_failed",
                    request_id,
                    pipeline_stage="cache",
                    duration_ms=self._elapsed_ms(cache_write_started_at),
                    error_type=type(exc).__name__,
                )

            self._log(
                "pipeline_completed",
                request_id,
                pipeline_stage="pipeline",
                duration_ms=self._elapsed_ms(pipeline_started_at),
            )
            return ChatResult(summary=summary, cached=False)
        except Exception as exc:
            self._log(
                "pipeline_failed",
                request_id,
                pipeline_stage="pipeline",
                duration_ms=self._elapsed_ms(pipeline_started_at),
                error_type=type(exc).__name__,
            )
            raise

    def _log(
        self,
        event_type: str,
        request_id: str,
        *,
        pipeline_stage: str,
        duration_ms: float | None = None,
        cache_status: str | None = None,
        error_type: str | None = None,
        payload: str | None = None,
    ) -> None:
        extra: dict[str, object] = {
            "event_type": event_type,
            "pipeline_stage": pipeline_stage,
            "request_id": request_id,
            "duration_ms": duration_ms,
            "cache_status": cache_status,
            "error_type": error_type,
        }
        if payload is not None:
            description = describe_payload(payload, self.settings.log_payload_max_length)
            extra.update(
                {
                    "payload_preview": description["preview"],
                    "payload_length": description["length"],
                    "payload_sha256": description["sha256"],
                }
            )
        logger.info(event_type, extra=extra)

    def _elapsed_ms(self, started_at: float) -> float:
        return round((time.perf_counter() - started_at) * 1000, 3)
