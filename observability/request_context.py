"""Request ID middleware and HTTP request logging."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import Request, Response

logger = logging.getLogger(__name__)


async def request_context_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Attach request_id to request state, response headers, and HTTP logs."""
    request_id = str(uuid4())
    request.state.request_id = request_id
    started_at = time.perf_counter()

    logger.info(
        "http_request_received",
        extra={
            "event_type": "http_request_received",
            "pipeline_stage": "http",
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
        },
    )

    try:
        response = await call_next(request)
    except Exception:
        duration_ms = round((time.perf_counter() - started_at) * 1000, 3)
        logger.exception(
            "http_request_failed",
            extra={
                "event_type": "http_request_failed",
                "pipeline_stage": "http",
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "duration_ms": duration_ms,
                "error_type": "Exception",
            },
        )
        raise

    duration_ms = round((time.perf_counter() - started_at) * 1000, 3)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "http_request_completed",
        extra={
            "event_type": "http_request_completed",
            "pipeline_stage": "http",
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
        },
    )
    return response
