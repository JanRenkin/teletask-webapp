import asyncio
import os
import tempfile

import httpx
import pytest

# Never let tests reach a real central unit, even when app.main is imported.
os.environ["TELETASK_HOST"] = "127.0.0.1"
os.environ["TELETASK_PORT"] = "1"
os.environ["TELETASK_BACKEND"] = "doip"
os.environ["TELETASK_CONFIG"] = os.path.join(tempfile.mkdtemp(), "config.yaml")

from app import main  # noqa: E402 - imported after the environment is pinned to localhost
from app.backends.doip import DoipBackend  # noqa: E402
from app.controller import Controller  # noqa: E402
from app.protocol import ON, Function  # noqa: E402
from app.simulator import Simulator  # noqa: E402


@pytest.fixture
async def app_on_simulator(tmp_path, monkeypatch):
    simulator = Simulator()
    simulator.states[(Function.RELAY, 1)] = ON
    simulator.states[(Function.DIMMER, 3)] = 40
    server = await simulator.serve("127.0.0.1", 0)
    client = Controller(DoipBackend("127.0.0.1", server.sockets[0].getsockname()[1]), [], read_only=True)
    config_path = tmp_path / "config.yaml"
    monkeypatch.setattr(main, "client", client)
    monkeypatch.setattr(main, "config", main.config_module.Config())
    monkeypatch.setattr(main, "CONFIG_PATH", config_path)
    monkeypatch.setattr(main, "view", main.view_module.View())
    monkeypatch.setattr(main, "VIEW_PATH", tmp_path / "view.json")
    await client.start()
    for _ in range(100):
        if client.connected:
            break
        await asyncio.sleep(0.02)
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http, simulator, config_path
    await client.stop()
    server.close()
    await server.wait_closed()
