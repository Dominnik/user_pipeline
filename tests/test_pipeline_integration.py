"""Local integration tests for the chat pipeline without external LLM calls."""

from __future__ import annotations

import logging

from fastapi.testclient import TestClient
from pydantic import SecretStr

import main
from api.routes import get_chat_service
from cache.memory_cache import MemoryTTLCache
from config.settings import Settings
from services.chat_service import ChatService


class FakeLLMClient:
    def __init__(self) -> None:
        self.calls = 0

    async def generate(self, prompt, request_id: str) -> str:
        self.calls += 1
        return "  Integrated summary.  "


def test_post_chat_uses_pipeline_cache_without_external_network(caplog) -> None:
    caplog.set_level(logging.INFO, logger="services.chat_service")
    fake_llm = FakeLLMClient()
    service = ChatService(
        settings=Settings(
            llm_base_url="https://llm.example.test",
            llm_api_key=SecretStr("test-api-key"),
            llm_model="test-model",
            llm_temperature=0.2,
        ),
        llm_client=fake_llm,
        cache=MemoryTTLCache(),
    )
    main.app.dependency_overrides[get_chat_service] = lambda: service

    try:
        with TestClient(main.app, raise_server_exceptions=False) as client:
            first = client.post("/chat", json={"message": "Text."})
            second = client.post("/chat", json={"message": "Text."})
    finally:
        main.app.dependency_overrides.clear()

    assert first.status_code == 200
    assert first.json()["cached"] is False
    assert second.status_code == 200
    assert second.json()["cached"] is True
    assert fake_llm.calls == 1
    assert "cache_miss" in caplog.text
    assert "cache_hit" in caplog.text
