"""Application entry point for the minimal LLM service."""

from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import FastAPI

from api.error_handlers import register_error_handlers
from api.routes import router
from cache.memory_cache import MemoryTTLCache
from config.settings import get_settings
from llm.client import LLMClient
from observability.logging_config import setup_logging
from observability.request_context import request_context_middleware
from services.chat_service import ChatService

settings = get_settings()
setup_logging(settings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create and dispose process-wide service dependencies."""
    app.state.settings = settings
    app.state.cache = MemoryTTLCache()
    app.state.http_client = httpx.AsyncClient()
    app.state.llm_client = LLMClient(settings, http_client=app.state.http_client)
    app.state.chat_service = ChatService(
        settings=settings,
        llm_client=app.state.llm_client,
        cache=app.state.cache,
    )
    try:
        yield
    finally:
        await app.state.http_client.aclose()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.middleware("http")(request_context_middleware)
app.include_router(router)
register_error_handlers(app)


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=False,
    )
