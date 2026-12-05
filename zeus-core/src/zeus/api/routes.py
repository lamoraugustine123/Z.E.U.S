"""REST API routes for the ZEUS backend."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from zeus.database import get_database
from zeus.llm.router import get_router

router = APIRouter(prefix="/api/v1")


class ChatRequest:
    def __init__(
        self,
        message: str,
        conversation_id: int | None = None,
        model: str | None = None,
        stream: bool = True,
    ):
        self.message = message
        self.conversation_id = conversation_id
        self.model = model
        self.stream = stream


@router.post("/chat", tags=["chat"])
async def chat(
    message: str,
    conversation_id: int | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    db = get_database()
    cid = conversation_id or db.create_conversation()
    db.add_message(cid, "user", message)

    router_llm = get_router()
    reply = await router_llm.chat(
        [{"role": "user", "content": message}], model=model, stream=False
    )

    content = _extract_content(reply)
    db.add_message(cid, "assistant", content, metadata={"model": model})
    return {"conversation_id": cid, "message": content, "model": model}


@router.get("/conversations", tags=["chat"])
async def list_conversations() -> list[dict[str, Any]]:
    db = get_database()
    rows = db.list_conversations()
    return [dict(r) for r in rows]


@router.post("/conversations", tags=["chat"])
async def create_conversation(title: str = "Untitled", model_used: str | None = None) -> dict[str, Any]:
    db = get_database()
    cid = db.create_conversation(title=title, model_used=model_used)
    return {"conversation_id": cid, "title": title}


@router.get("/conversations/{conversation_id}/messages", tags=["chat"])
async def get_messages(conversation_id: int) -> list[dict[str, Any]]:
    db = get_database()
    rows = db.get_messages(conversation_id)
    return [dict(r) for r in rows]


def _extract_content(reply: Any) -> str:
    if isinstance(reply, str):
        return reply
    if isinstance(reply, dict):
        # Ollama chat response
        message = reply.get("message", {})
        if isinstance(message, dict):
            return message.get("content", "")
        return str(reply)
    return str(reply)
