"""Tests for LLM response postprocessing."""

import pytest

from llm.errors import InvalidLLMResponseError
from llm.postprocessor import postprocess_response


def test_postprocess_accepts_regular_text() -> None:
    assert postprocess_response("Short summary.") == "Short summary."


def test_postprocess_strips_outer_whitespace() -> None:
    assert postprocess_response("  Short summary.  ") == "Short summary."


def test_postprocess_collapses_extra_inner_spaces() -> None:
    assert postprocess_response("Short   summary.") == "Short summary."


def test_postprocess_collapses_multiple_blank_lines() -> None:
    text = "Line one.\n\n\n   \nLine two."

    assert postprocess_response(text) == "Line one.\n\nLine two."


def test_postprocess_rejects_empty_string() -> None:
    with pytest.raises(InvalidLLMResponseError, match="must not be empty"):
        postprocess_response("")


def test_postprocess_rejects_whitespace_only_string() -> None:
    with pytest.raises(InvalidLLMResponseError, match="must not be empty"):
        postprocess_response("   \n\t   ")


@pytest.mark.parametrize("value", [None, 123, {"text": "summary"}, ["summary"]])
def test_postprocess_rejects_invalid_type(value: object) -> None:
    with pytest.raises(InvalidLLMResponseError, match="must be a string"):
        postprocess_response(value)
