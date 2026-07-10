"""Postprocess already extracted model text."""

import re
from typing import Any

from llm.errors import InvalidLLMResponseError


def postprocess_response(text: Any) -> str:
    """Validate and lightly normalize extracted LLM response text."""
    if not isinstance(text, str):
        raise InvalidLLMResponseError("LLM response text must be a string")

    stripped = text.strip()
    if not stripped:
        raise InvalidLLMResponseError("LLM response text must not be empty")

    normalized = re.sub(r"[ \t]+", " ", stripped)
    normalized = re.sub(r"\n\s*\n+", "\n\n", normalized)
    normalized = re.sub(r" *\n *", "\n", normalized)

    if not normalized:
        raise InvalidLLMResponseError("LLM response text must not be empty")

    return normalized
