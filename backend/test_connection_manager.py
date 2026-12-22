import asyncio

from connection_manager import ConnectionManager


class FakeWebSocket:
    def __init__(self):
        self.accepted = False
        self.messages = []
        self.closed = False

    async def accept(self):
        self.accepted = True

    async def send_json(self, payload):
        if self.closed:
            raise RuntimeError("disconnected")
        await asyncio.sleep(0)
        self.messages.append(payload)

    async def receive_text(self):
        await asyncio.sleep(3600)


def test_replay_precedes_live_and_reconnect_deduplicates():
    async def scenario():
        manager = ConnectionManager()
        websocket = FakeWebSocket()

        replay_payloads = [
            {"sequence": 8, "runs": 1},
            {"sequence": 9, "runs": 4},
        ]

        async def replay_then_subscribe():
            await websocket.accept()
            async with manager.lock:
                manager.connections.setdefault("demo", set()).add(websocket)
                await websocket.send_json({"type": "replay_start"})
                for payload in replay_payloads:
                    await websocket.send_json(payload)
                await websocket.send_json({"type": "replay_end"})

        replay_task = asyncio.create_task(replay_then_subscribe())
        live_task = asyncio.create_task(
            manager.broadcast("demo", {"sequence": 10, "runs": 6})
        )
        await asyncio.gather(replay_task, live_task)

        sequences = [
            payload["sequence"]
            for payload in websocket.messages
            if "sequence" in payload
        ]
        assert sequences == [8, 9, 10]
        assert len(sequences) == len(set(sequences))

    asyncio.run(scenario())


def test_multiple_clients_receive_live_and_disconnected_client_removed():
    async def scenario():
        manager = ConnectionManager()
        first = FakeWebSocket()
        second = FakeWebSocket()

        await first.accept()
        await second.accept()
        async with manager.lock:
            manager.connections["demo"] = {first, second}

        second.closed = True
        await manager.broadcast("demo", {"sequence": 15, "runs": 2})

        assert [payload["sequence"] for payload in first.messages] == [15]
        assert second.closed is True
        assert second not in manager.connections["demo"]

    asyncio.run(scenario())
