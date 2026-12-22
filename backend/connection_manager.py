import asyncio

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self):
        self.connections: dict[str, set[WebSocket]] = {}
        self.lock = asyncio.Lock()

    async def connect(self, match_id: str, websocket: WebSocket):
        await websocket.accept()
        async with self.lock:
            self.connections.setdefault(match_id, set()).add(websocket)

    async def subscribe_and_replay(
        self,
        match_id: str,
        websocket: WebSocket,
        replay_payloads: list[dict],
    ):
        await websocket.accept()
        async with self.lock:
            self.connections.setdefault(match_id, set()).add(websocket)
            await websocket.send_json(
                {
                    "type": "replay_start",
                    "match_id": match_id,
                    "ball_count": len(replay_payloads),
                }
            )
            for payload in replay_payloads:
                await websocket.send_json(payload)
            await websocket.send_json(
                {
                    "type": "replay_end",
                    "match_id": match_id,
                    "ball_count": len(replay_payloads),
                }
            )

    def disconnect(self, match_id: str, websocket: WebSocket):
        connections = self.connections.get(match_id)
        if connections:
            connections.discard(websocket)
            if not connections:
                del self.connections[match_id]

    async def broadcast(self, match_id: str, payload: dict):
        async with self.lock:
            stale = []
            connections = tuple(self.connections.get(match_id, set()))
            for websocket in connections:
                try:
                    await websocket.send_json(payload)
                except Exception:
                    stale.append(websocket)

            for websocket in stale:
                self.disconnect(match_id, websocket)


manager = ConnectionManager()
