"""WebSocket endpoint for real-time chat communication."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from zeus.database import get_database

logger = logging.getLogger("zeus.api.websocket")

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    db = get_database()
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
                reply = f"Echo: {message}"
                db.add_message(cid, "assistant", reply)
                await ws.send_text(
                    json.dumps(
                        {
                            "type": "chat",
                            "conversation_id": cid,
                            "message": reply,
                        }
                    )
                )
            elif msg_type == "ping":
                await ws.send_text(json.dumps({"type": "pong"}))
            else:
                await ws.send_text(json.dumps({"error": f"unknown type: {msg_type}"}))
    except WebSocketDisconnect:
        logger.info("websocket.disconnected")
