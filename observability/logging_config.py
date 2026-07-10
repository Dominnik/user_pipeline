"""Structured JSON logging setup."""

from __future__ import annotations

import json
import logging
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


LOG_RECORD_FIELDS = {
    "args",
    "asctime",
    "created",
    "exc_info",
    "exc_text",
    "filename",
    "funcName",
    "levelname",
    "levelno",
    "lineno",
    "module",
    "msecs",
    "message",
    "msg",
    "name",
    "pathname",
    "process",
    "processName",
    "relativeCreated",
    "stack_info",
    "thread",
    "threadName",
}

OUTPUT_FIELDS = (
    "timestamp",
    "level",
    "logger",
    "event_type",
    "pipeline_stage",
    "request_id",
    "method",
    "path",
    "status_code",
    "attempt",
    "max_attempts",
    "duration_ms",
    "cache_status",
    "http_status",
    "error_type",
    "payload_preview",
    "payload_length",
    "payload_sha256",
    "message",
)

SENSITIVE_MARKERS = (
    "authorization",
    "api-key",
    "api_key",
    "apikey",
    "llm_api_key",
    "secret",
    "token",
)


class JsonFormatter(logging.Formatter):
    """Format log records as compact JSON objects."""

    def __init__(self, payload_max_length: int) -> None:
        super().__init__()
        self.payload_max_length = payload_max_length

    def format(self, record: logging.LogRecord) -> str:
        event = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                tz=timezone.utc,
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event_type": getattr(record, "event_type", None),
            "pipeline_stage": getattr(record, "pipeline_stage", None),
            "request_id": getattr(record, "request_id", None),
            "method": getattr(record, "method", None),
            "path": getattr(record, "path", None),
            "status_code": getattr(record, "status_code", None),
            "attempt": getattr(record, "attempt", None),
            "max_attempts": getattr(record, "max_attempts", None),
            "duration_ms": getattr(record, "duration_ms", None),
            "cache_status": getattr(record, "cache_status", None),
            "http_status": getattr(record, "http_status", None),
            "error_type": getattr(record, "error_type", None),
            "payload_preview": getattr(record, "payload_preview", None),
            "payload_length": getattr(record, "payload_length", None),
            "payload_sha256": getattr(record, "payload_sha256", None),
            "message": record.getMessage(),
        }

        sanitized = {key: self._sanitize(value) for key, value in event.items()}
        return json.dumps(sanitized, ensure_ascii=True, separators=(",", ":"))

    def _sanitize(self, value: Any) -> Any:
        if value is None or isinstance(value, (int, float, bool)):
            return value

        text = str(value)
        lowered = text.lower()
        if any(marker in lowered for marker in SENSITIVE_MARKERS):
            return "[REDACTED]"

        if len(text) > self.payload_max_length:
            return f"{text[: self.payload_max_length]}..."

        return text


def setup_logging(settings: Any) -> None:
    """Configure console and file JSON logging without duplicate handlers."""
    root_logger = logging.getLogger()

    for handler in list(root_logger.handlers):
        if getattr(handler, "_minimal_llm_service_handler", False):
            root_logger.removeHandler(handler)
            handler.close()

    log_level = getattr(logging, str(settings.log_level).upper(), logging.INFO)
    root_logger.setLevel(log_level)

    formatter = JsonFormatter(
        payload_max_length=int(settings.log_payload_max_length),
    )

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(log_level)
    console_handler._minimal_llm_service_handler = True

    log_file = Path(settings.log_file)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.setLevel(log_level)
    file_handler._minimal_llm_service_handler = True

    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def describe_payload(text: str, max_length: int) -> dict[str, str | int]:
    """Return a bounded, non-secret description of text payload."""
    preview = text[:max_length]
    if len(text) > max_length:
        preview = f"{preview}..."

    lowered = preview.lower()
    if any(marker in lowered for marker in SENSITIVE_MARKERS):
        preview = "[REDACTED]"

    return {
        "preview": preview,
        "length": len(text),
        "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }
