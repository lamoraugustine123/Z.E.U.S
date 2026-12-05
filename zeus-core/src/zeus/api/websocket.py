"""WebSocket endpoint for real-time chat communication."""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from zeus.database import get_database
from zeus.llm.router import get_router

logger = logging.getLogger("zeus.api.websocket")

router = APIRouter()


def _extract_content(reply: Any) -> str:
    if isinstance(reply, str):
        return reply
    if isinstance(reply, dict):
        message = reply.get("message", {})
        if isinstance(message, dict):
            return message.get("content", "")
        return str(reply)
    return str(reply)


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    db = get_database()
    router_llm = get_router()
    try:
        while True:
            data = await ws.receive_text()
            try:
                payload = json.loads(data)
            except json.JSONDecodeError:
                await ws.send_text(json.dumps({"error": "invalid json"}))
                continue
            msg_type = payload.get("type", "chat")
            if msg_type == "chat":
                message = payload.get("message", "")
                cid = payload.get("conversation_id") or db.create_conversation()
                db.add_message(cid, "user", message)
                result = await router_llm.chat_with_tools(
                    [{"role": "user", "content": message}], stream=False
                )
                content = _extract_content(result.get("message", {}))
                tool_calls = result.get("tool_calls_executed", [])
                db.add_message(
                    cid,
                    "assistant",
                    content,
                    metadata={"tool_calls": tool_calls},
                )
                await ws.send_text(
                    json.dumps(
                        {
                            "type": "chat",
                            "conversation_id": cid,
                            "message": content,
                            "tool_calls": tool_calls,
                        }
                    )
                )
            elif msg_type == "ping":
                await ws.send_text(json.dumps({"type": "pong"}))
            else:
                await ws.send_text(json.dumps({"error": f"unknown type: {msg_type}"}))
    except WebSocketDisconnect:
        logger.info("websocket.disconnected")
