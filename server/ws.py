"""WebSocket connection manager for broadcasting agent events to clients."""

from __future__ import annotations

import json
import logging

from fastapi import WebSocket

log = logging.getLogger("ws")


class WebSocketManager:
    """Manages active WebSocket connections and broadcasts events."""

    def __init__(self):
        self.connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.connections:
            self.connections.remove(websocket)

    async def broadcast(self, event: dict):
        """Send an event to all connected clients."""
        etype = event.get("type", "?")
        n = len(self.connections)
        if n == 0:
            log.warning("[broadcast] NO clients connected! Dropping event: %s", etype)
            return
        message = json.dumps(event, ensure_ascii=False)
        preview = message[:120] + "..." if len(message) > 120 else message
        log.info("[broadcast] type=%s → %d client(s) | %s", etype, n, preview)
        stale: list[WebSocket] = []
        for ws in self.connections:
            try:
                await ws.send_text(message)
            except Exception as exc:
                log.warning("[broadcast] Send failed: %s", exc)
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)
