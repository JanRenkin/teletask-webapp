import asyncio

import pytest

from app.client import ReadOnlyError, TeletaskClient
from app.protocol import ON, TOGGLE, Command, Function
from app.simulator import Simulator


@pytest.fixture
async def unit():
    simulator = Simulator()
    simulator.states[(Function.RELAY, 1)] = ON
    simulator.states[(Function.DIMMER, 2)] = 40
    server = await simulator.serve("127.0.0.1", 0)
    yield simulator, server.sockets[0].getsockname()[1]
    server.close()


async def connected_client(port, read_only):
    client = TeletaskClient(
        "127.0.0.1", port, [(Function.RELAY, 1), (Function.DIMMER, 2)], read_only=read_only
    )
    await client.start()
    for _ in range(100):
        if len(client.states) == 2:
            return client
        await asyncio.sleep(0.02)
    raise AssertionError("Initial states not received")


async def test_reads_initial_states(unit):
    simulator, port = unit
    client = await connected_client(port, read_only=True)
    assert client.states == {"relay:1": ON, "dimmer:2": 40}
    assert Command.SET not in [command for command, _ in simulator.received]
    await client.stop()


async def test_read_only_never_sends_set(unit):
    simulator, port = unit
    client = await connected_client(port, read_only=True)
    with pytest.raises(ReadOnlyError):
        await client.set(Function.RELAY, 1, TOGGLE)
    assert Command.SET not in [command for command, _ in simulator.received]
    await client.stop()


async def test_set_updates_state_from_event(unit):
    _, port = unit
    client = await connected_client(port, read_only=False)
    updates = []
    client.subscribe(lambda key, state: updates.append((key, state)))
    await client.set(Function.RELAY, 1, TOGGLE)
    await asyncio.sleep(0.05)
    assert updates == [("relay:1", 0)]
    await client.stop()
