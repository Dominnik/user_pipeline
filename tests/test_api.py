"""Tests for FastAPI health, chat, and error responses."""

from __future__ import annotations

from uuid import UUID

import pytest
from fastapi.testclient import TestClient

import main
from api.routes import get_chat_service
from llm.errors import (
    InvalidLLMResponseError,
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMRateLimitError,
    LLMResponseFormatError,
    LLMUnavailableError,
)
from services.chat_service import ChatResult


class FakeChatService:
    """Fake ChatService for route tests."""

    def __init__(self, result: ChatResult | Exception) -> None:
        self.result = result
        self.calls: list[tuple[str, str]] = []

    async def summarize(self, message: str, request_id: str) -> ChatResult:
        self.calls.append((message, request_id))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def client():
    main.app.dependency_overrides.clear()
    with TestClient(main.app, raise_server_exceptions=False) as test_client:
        yield test_client
    main.app.dependency_overrides.clear()


def override_service(service: FakeChatService) -> None:
    main.app.dependency_overrides[get_chat_service] = lambda: service


def assert_error_contract(response, status_code: int, code: str) -> None:
    assert response.status_code == status_code
    body = response.json()
    assert set(body) == {"error", "request_id"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str)
    assert UUID(body["request_id"])
    assert response.headers["X-Request-ID"] == body["request_id"]
    assert response.headers["content-type"].startswith("application/json")


def test_health_returns_200(client) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_post_chat_returns_200_for_valid_message(client) -> None:
    service = FakeChatService(ChatResult(summary="Summary.", cached=False))
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})

    assert response.status_code == 200


def test_successful_response_matches_chat_response(client) -> None:
    service = FakeChatService(ChatResult(summary="Summary.", cached=False))
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})
    body = response.json()

    assert body["summary"] == "Summary."
    assert body["cached"] is False
    assert UUID(body["request_id"])


def test_cached_false_is_returned(client) -> None:
    service = FakeChatService(ChatResult(summary="Summary.", cached=False))
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})

    assert response.json()["cached"] is False


def test_cached_true_is_returned(client) -> None:
    service = FakeChatService(ChatResult(summary="Summary.", cached=True))
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})

    assert response.json()["cached"] is True


def test_request_id_is_valid_uuid(client) -> None:
    service = FakeChatService(ChatResult(summary="Summary.", cached=False))
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})

    assert UUID(response.json()["request_id"])


def test_request_id_header_matches_body(client) -> None:
    service = FakeChatService(ChatResult(summary="Summary.", cached=False))
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})

    assert response.headers["X-Request-ID"] == response.json()["request_id"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"message": ""},
        {"message": "   "},
        {"message": "a" * 1001},
        {"message": 123},
    ],
)
def test_validation_errors_return_400(client, payload: dict) -> None:
    service = FakeChatService(ChatResult(summary="Summary.", cached=False))
    override_service(service)

    response = client.post("/chat", json=payload)

    assert_error_contract(response, 400, "validation_error")


def test_validation_response_matches_error_response(client) -> None:
    response = client.post("/chat", json={})

    assert_error_contract(response, 400, "validation_error")


@pytest.mark.parametrize(
    "error",
    [
        LLMUnavailableError("provider down"),
        LLMConfigurationError("missing key"),
        LLMRateLimitError("rate limited"),
        LLMAuthenticationError("bad auth"),
        LLMResponseFormatError("bad response"),
        InvalidLLMResponseError("empty"),
    ],
)
def test_llm_errors_return_503(client, error: Exception) -> None:
    service = FakeChatService(error)
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})

    assert_error_contract(response, 503, "llm_unavailable")


def test_503_response_matches_error_response(client) -> None:
    service = FakeChatService(LLMUnavailableError("provider down"))
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})

    assert_error_contract(response, 503, "llm_unavailable")


def test_unexpected_exception_returns_500(client) -> None:
    service = FakeChatService(RuntimeError("database password: secret"))
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})

    assert_error_contract(response, 500, "internal_error")


def test_500_response_matches_error_response(client) -> None:
    service = FakeChatService(RuntimeError("boom"))
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})

    assert_error_contract(response, 500, "internal_error")


def test_internal_exception_text_is_not_returned(client) -> None:
    service = FakeChatService(RuntimeError("database password: secret"))
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})

    assert "database password" not in response.text
    assert "secret" not in response.text


def test_api_key_is_not_returned_to_user(client) -> None:
    service = FakeChatService(LLMConfigurationError("test-api-key"))
    override_service(service)

    response = client.post("/chat", json={"message": "Text."})

    assert "test-api-key" not in response.text


@pytest.mark.parametrize(
    "error",
    [
        {},
        {"message": ""},
        {"message": "a" * 1001},
        {"message": 123},
        {"service_error": LLMUnavailableError("provider down")},
        {"service_error": RuntimeError("boom")},
    ],
)
def test_error_responses_contain_request_id_and_header(client, error: dict) -> None:
    if "service_error" in error:
        override_service(FakeChatService(error["service_error"]))
        response = client.post("/chat", json={"message": "Text."})
    else:
        response = client.post("/chat", json=error)

    body = response.json()
    assert UUID(body["request_id"])
    assert response.headers["X-Request-ID"] == body["request_id"]
