"""Tests for JSON log formatting and sensitive data filtering."""

from __future__ import annotations

import io
import json
import logging

from observability.logging_config import JsonFormatter, describe_payload


def test_json_formatter_outputs_valid_json_line() -> None:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter(payload_max_length=20))
    logger = logging.getLogger("tests.json_logging")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)

    logger.info(
        "event",
        extra={
            "event_type": "test_event",
            "pipeline_stage": "test",
            "request_id": "req-1",
            "payload_preview": "hello",
            "payload_length": 5,
            "payload_sha256": "abc",
        },
    )

    parsed = json.loads(stream.getvalue())
    assert parsed["event_type"] == "test_event"
    assert parsed["payload_preview"] == "hello"


def test_logs_redact_sensitive_values() -> None:
    formatter = JsonFormatter(payload_max_length=100)
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Authorization: Bearer test-api-key",
        args=(),
        exc_info=None,
    )

    output = formatter.format(record)

    assert "test-api-key" not in output
    assert "Authorization" not in output
    assert "Bearer" not in output


def test_payload_description_is_bounded_and_hashes_full_text() -> None:
    description = describe_payload("abcdef", max_length=3)

    assert description["preview"] == "abc..."
    assert description["length"] == 6
    assert len(description["sha256"]) == 64
