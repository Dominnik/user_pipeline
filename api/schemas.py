"""Pydantic schemas for chat API requests and responses."""

from pydantic import BaseModel, field_validator

from config.settings import get_settings


class ChatRequest(BaseModel):
    """Request body for the future chat endpoint."""

    message: str

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        """Validate message content using the configured maximum length."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("message must not be empty")

        max_length = get_settings().max_message_length
        if len(stripped) > max_length:
            raise ValueError(f"message must be at most {max_length} characters")

        return stripped


class ChatResponse(BaseModel):
    """Successful response body for the future chat endpoint."""

    summary: str
    cached: bool
    request_id: str


class ErrorBody(BaseModel):
    """Structured error details."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    """Structured API error response."""

    error: ErrorBody
    request_id: str
