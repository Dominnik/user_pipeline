"""Application error handlers with a stable JSON error contract."""

from __future__ import annotations

import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from api.schemas import ErrorBody, ErrorResponse
from llm.errors import (
    InvalidLLMResponseError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMError,
    LLMRateLimitError,
    LLMResponseFormatError,
    LLMUnavailableError,
)

logger = logging.getLogger(__name__)

LLM_UNAVAILABLE_MESSAGE = "Сервис временно недоступен. Попробуйте позже."
INTERNAL_ERROR_MESSAGE = "Произошла внутренняя ошибка. Попробуйте позже."


def register_error_handlers(app) -> None:
    """Register application-level exception handlers."""
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    for error_type in (
        LLMConfigurationError,
        LLMUnavailableError,
        LLMRateLimitError,
        LLMAuthenticationError,
        LLMResponseFormatError,
        InvalidLLMResponseError,
        LLMError,
    ):
        app.add_exception_handler(error_type, llm_exception_handler)
    app.add_exception_handler(Exception, unexpected_exception_handler)


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Return a short Russian validation error instead of FastAPI 422 detail."""
    request_id = _request_id(request)
    message = _validation_message(exc)
    logger.info(
        "validation_error",
        extra={
            "event_type": "validation_error",
            "pipeline_stage": "http",
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": 400,
            "error_type": type(exc).__name__,
        },
    )
    return _error_response(
        status_code=400,
        code="validation_error",
        message=message,
        request_id=request_id,
    )


async def llm_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return a safe fallback response for expected LLM-layer failures."""
    request_id = _request_id(request)
    logger.info(
        "llm_fallback_returned",
        extra={
            "event_type": "llm_fallback_returned",
            "pipeline_stage": "http",
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": 503,
            "error_type": type(exc).__name__,
        },
    )
    return _error_response(
        status_code=503,
        code="llm_unavailable",
        message=LLM_UNAVAILABLE_MESSAGE,
        request_id=request_id,
    )


async def unexpected_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return a generic internal error without leaking exception details."""
    request_id = _request_id(request)
    logger.exception(
        "internal_error",
        extra={
            "event_type": "internal_error",
            "pipeline_stage": "http",
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": 500,
            "error_type": type(exc).__name__,
        },
    )
    return _error_response(
        status_code=500,
        code="internal_error",
        message=INTERNAL_ERROR_MESSAGE,
        request_id=request_id,
    )


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request_id: str,
) -> JSONResponse:
    response = ErrorResponse(
        error=ErrorBody(code=code, message=message),
        request_id=request_id,
    )
    return JSONResponse(
        status_code=status_code,
        content=response.model_dump(),
        headers={"X-Request-ID": request_id},
    )


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")


def _validation_message(exc: RequestValidationError) -> str:
    errors = exc.errors()
    for error in errors:
        location = error.get("loc", ())
        if "message" not in location:
            continue
        error_type = str(error.get("type", ""))
        error_message = str(error.get("msg", ""))
        if error_type == "missing":
            return "Поле message обязательно"
        if "string_type" in error_type:
            return "Поле message должно быть строкой"
        if "must not be empty" in error_message:
            return "Поле message не должно быть пустым"
        if "at most" in error_message:
            return "Длина message не должна превышать 1000 символов"
    return "Некорректный запрос"
