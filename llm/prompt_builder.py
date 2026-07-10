"""Prompt builder for short text summarization."""

from dataclasses import dataclass


SYSTEM_PROMPT = (
    "Ты — полезный ассистент по суммаризации текста. "
    "Сформируй краткое, точное и нейтральное резюме. "
    "Не добавляй факты, отсутствующие в исходном тексте."
)


@dataclass(frozen=True)
class PromptPayload:
    """Immutable prompt data for an OpenAI-compatible chat API."""

    system_prompt: str
    user_prompt: str
    prompt_version: str
    messages: list[dict[str, str]]


def build_prompt(message: str, prompt_version: str) -> PromptPayload:
    """Build deterministic summarization prompt data without side effects."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": message},
    ]
    return PromptPayload(
        system_prompt=SYSTEM_PROMPT,
        user_prompt=message,
        prompt_version=prompt_version,
        messages=messages,
    )
