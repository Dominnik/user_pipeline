"""HTTP routes for the service."""

from fastapi import APIRouter, Depends, Request

from api.schemas import ChatRequest, ChatResponse
from services.chat_service import ChatService

router = APIRouter()


def get_chat_service(request: Request) -> ChatService:
    """Return the process-wide chat service from application state."""
    return request.app.state.chat_service


@router.get("/health")
async def health() -> dict[str, str]:
    """Return a minimal health check response."""
    return {"status": "ok"}


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    request: Request,
    service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    """Summarize user text through the business service."""
    request_id = request.state.request_id
    result = await service.summarize(body.message, request_id)
    return ChatResponse(
        summary=result.summary,
        cached=result.cached,
        request_id=request_id,
    )
