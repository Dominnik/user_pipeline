"""Domain exceptions for LLM response handling."""


class LLMError(Exception):
    """Base exception for LLM client failures."""


class LLMConfigurationError(LLMError):
    """Raised when required LLM settings are missing or invalid."""


class LLMUnavailableError(LLMError):
    """Raised when the LLM service is temporarily unavailable."""


class LLMAuthenticationError(LLMError):
    """Raised when the LLM service rejects authentication."""


class LLMRateLimitError(LLMUnavailableError):
    """Raised when rate limits persist after retry attempts."""


class LLMResponseFormatError(LLMError):
    """Raised when the LLM response JSON is invalid or unexpected."""


class InvalidLLMResponseError(ValueError):
    """Raised when model output is missing, empty, or has an unexpected type."""
