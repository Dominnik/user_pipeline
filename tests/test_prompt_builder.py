"""Tests for deterministic prompt building."""

from llm.prompt_builder import SYSTEM_PROMPT, build_prompt


def test_prompt_contains_system_and_user_messages() -> None:
    payload = build_prompt("Text to summarize.", "v1")

    assert payload.messages[0]["role"] == "system"
    assert payload.messages[1]["role"] == "user"


def test_prompt_preserves_user_text_meaning() -> None:
    message = "First fact. Second fact."

    payload = build_prompt(message, "v1")

    assert payload.user_prompt == message
    assert payload.messages[1]["content"] == message


def test_prompt_version_is_preserved() -> None:
    payload = build_prompt("Text.", "v2")

    assert payload.prompt_version == "v2"


def test_system_prompt_does_not_include_secrets_or_env_config() -> None:
    lowered = SYSTEM_PROMPT.lower()

    assert "api_key" not in lowered
    assert "authorization" not in lowered
    assert "llm_api_key" not in lowered
    assert "llm_base_url" not in lowered


def test_prompt_builder_is_deterministic() -> None:
    first = build_prompt("Text.", "v1")
    second = build_prompt("Text.", "v1")

    assert first == second
