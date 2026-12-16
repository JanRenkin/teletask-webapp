import asyncio

import httpx
import pytest
import yaml

from app import main
from app.client import TeletaskClient
from app.protocol import ON, Command, Function
from app.simulator import Simulator
from tests.nbt_fixture import SAMPLE, build_nbt


@pytest.fixture
async def app_on_simulator(tmp_path, monkeypatch):
    simulator = Simulator()
    simulator.states[(Function.RELAY, 1)] = ON
    simulator.states[(Function.DIMMER, 3)] = 40
    server = await simulator.serve("127.0.0.1", 0)
    client = TeletaskClient("127.0.0.1", server.sockets[0].getsockname()[1], [], read_only=True)
    config_path = tmp_path / "config.yaml"
    monkeypatch.setattr(main, "client", client)
    monkeypatch.setattr(main, "config", main.config_module.Config())
    monkeypatch.setattr(main, "CONFIG_PATH", config_path)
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


async def test_upload_writes_config_and_reads_new_states(app_on_simulator):
    http, simulator, config_path = app_on_simulator
    updates = []
    main.client.subscribe(lambda key, value: updates.append(key))

    response = await http.post("/api/config/nbt", content=build_nbt(SAMPLE))

    assert response.status_code == 200
    assert response.json() == {"rooms": 6, "components": 7}
    assert yaml.safe_load(config_path.read_text())["rooms"][2]["name"] == "Living"
    components = {c["key"]: c["state"] for r in (await http.get("/api/state")).json()["rooms"] for c in r["components"]}
    assert components["relay:1"] == ON
    assert components["dimmer:3"] == 40
    assert "config" in updates
    assert Command.SET not in [command for command, _ in simulator.received]


async def test_rejected_upload_keeps_config(app_on_simulator):
    http, _, config_path = app_on_simulator

    response = await http.post("/api/config/nbt", content=build_nbt(SAMPLE, password=b"other"))

    assert response.status_code == 422
    assert "unexpected password" in response.json()["detail"]
    assert not config_path.exists()
