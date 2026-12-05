"""REST API routes for the ZEUS backend."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from zeus.database import get_database

router = APIRouter(prefix="/api/v1")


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
