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
                model = payload.get("model")
                provider = payload.get("provider")
                cid = payload.get("conversation_id") or db.create_conversation()
                db.add_message(cid, "user", message)
                result = await router_llm.chat_with_tools(
                    [{"role": "user", "content": message}], model=model, provider=provider, stream=False, max_tool_steps=12
                )
                content = _extract_content(result.get("message", {}))
                tool_calls = result.get("tool_calls_executed", [])
                model_used = result.get("model")
                provider_used = result.get("provider")
                if result.get("needs_prompt") and result.get("capability"):
                    await ws.send_text(
                        json.dumps(
                            {
                                "type": "permission_required",
                                "conversation_id": cid,
                                "message": "",
                                "model": model_used,
                                "provider": provider_used,
                                "tool_calls": tool_calls,
                                "needs_prompt": True,
                                "capability": result["capability"],
                                "description": result.get("description", ""),
                                "high_risk": bool(result.get("high_risk", False)),
                                "previously_denied": bool(result.get("previously_denied", False)),
                                "pending_tool_call": result.get("pending_tool_call"),
                            }
                        )
                    )
                    continue
                db.add_message(
                    cid,
                    "assistant",
                    content,
                    metadata={"model": model_used, "provider": provider_used, "tool_calls": tool_calls},
                )
                await ws.send_text(
                    json.dumps(
                        {
                            "type": "chat",
                            "conversation_id": cid,
                            "message": content,
                            "model": model_used,
                            "provider": provider_used,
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
