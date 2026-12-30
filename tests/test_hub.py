"""Le Hub fonctionne sans WebSocket : preuve qu'un autre transport (Bluetooth) pourra s'y brancher."""

import asyncio
import json

from server.config import Config
from server.hub import Hub
from server.input_backend.base import InputBackend
from server.transport import Connection


class FakeBackend(InputBackend):
    def __init__(self):
        self.calls = []

    def move(self, dx, dy): self.calls.append(("move", dx, dy))
    def click(self, b): self.calls.append(("click", b))
    def press(self, b): pass
    def release(self, b): pass
    def scroll(self, dx, dy): pass
    def shortcut(self, n): self.calls.append(("shortcut", n))
    def key(self, n, c=1): self.calls.append(("key", n, c))
    def type_text(self, t): self.calls.append(("type", t))
    def release_all(self): self.calls.append(("release_all",))


class FakeConnection(Connection):
    label = "test"

    def __init__(self):
        self.sent = []

    async def send(self, msg):
        self.sent.append(msg)

    def types(self):
        return [m["t"] for m in self.sent]


def test_hub_without_websocket(tmp_path):
    async def scenario():
        backend = FakeBackend()
        hub = Hub(backend, Config(tmp_path))
        conn = FakeConnection()
        await hub.connect(conn)
        assert conn.types()[:3] == ["clips", "launchers", "addresses"]

        await hub.handle_raw(conn, json.dumps({"t": "ping", "id": 7}))
        assert conn.sent[-1] == {"t": "pong", "id": 7}

        await hub.handle_raw(conn, json.dumps({"t": "move", "dx": 3, "dy": -2}))
        await hub.handle_raw(conn, json.dumps({"t": "type", "text": "x^(2) "}))
        await hub.handle_raw(conn, "pas du json")
        await hub.handle_raw(conn, json.dumps({"t": "run", "cmd": "calc.exe"}))
        assert backend.calls == [("move", 3.0, -2.0), ("type", "x^(2) ")]

        await hub.set_addresses([{"label": "Nom fixe du PC", "url": "http://x-tactile.local:8765"}])
        assert conn.sent[-1]["t"] == "addresses"

        hub.disconnect(conn)
        assert backend.calls[-1] == ("release_all",)
        assert conn not in hub.connections

    asyncio.run(scenario())


def test_receive_image_rejects_bad_input(tmp_path):
    async def scenario():
        hub = Hub(FakeBackend(), Config(tmp_path))
        assert (await hub.receive_image(b"x", "exec"))[0] == 400
        assert (await hub.receive_image(b"pas une image", "copy"))[0] == 400

    asyncio.run(scenario())
