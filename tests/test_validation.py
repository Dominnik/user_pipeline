"""Tests for chat request validation."""

import pytest
from pydantic import ValidationError

from api.schemas import ChatRequest


def test_chat_request_accepts_valid_message() -> None:
    request = ChatRequest(message="Summarize this text.")

    assert request.message == "Summarize this text."


def test_chat_request_strips_outer_whitespace() -> None:
    request = ChatRequest(message="  Summarize this text.  ")

    assert request.message == "Summarize this text."


def test_chat_request_rejects_empty_string() -> None:
    with pytest.raises(ValidationError, match="message must not be empty"):
        ChatRequest(message="")


def test_chat_request_rejects_whitespace_only_string() -> None:
    with pytest.raises(ValidationError, match="message must not be empty"):
        ChatRequest(message="   \n\t   ")


def test_chat_request_requires_message() -> None:
    with pytest.raises(ValidationError):
        ChatRequest()


def test_chat_request_accepts_exactly_1000_characters() -> None:
    request = ChatRequest(message="a" * 1000)

    assert request.message == "a" * 1000


def test_chat_request_rejects_1001_characters() -> None:
    with pytest.raises(ValidationError, match="message must be at most 1000"):
        ChatRequest(message="a" * 1001)
