import asyncio

import pytest

from app.backends.doip import DoipBackend
from app.controller import Controller, ReadOnlyError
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
    await server.wait_closed()


async def connected_controller(port, read_only):
    controller = Controller(DoipBackend("127.0.0.1", port), [("relay", 1), ("dimmer", 2)], read_only=read_only)
    await controller.start()
    for _ in range(100):
        if len(controller.states) == 2:
            return controller
        await asyncio.sleep(0.02)
    raise AssertionError("Initial states not received")


async def test_reads_initial_states_and_subscribes_to_events(unit):
    simulator, port = unit
    controller = await connected_controller(port, read_only=True)
    assert controller.states == {"relay:1": ON, "dimmer:2": 40}
    commands = [command for command, _ in simulator.received]
    assert commands.count(Command.LOG) == 2
    assert Command.SET not in commands
    await controller.stop()


async def test_get_state_returns_the_value_reported_by_the_unit(unit):
    _, port = unit
    controller = await connected_controller(port, read_only=True)
    assert await controller.backend.get_state("dimmer", 2) == 40
    await controller.stop()


async def test_read_only_never_sends_set(unit):
    simulator, port = unit
    controller = await connected_controller(port, read_only=True)
    with pytest.raises(ReadOnlyError):
        await controller.set("relay", 1, TOGGLE)
    assert Command.SET not in [command for command, _ in simulator.received]
    await controller.stop()


async def test_set_updates_state_from_event(unit):
    _, port = unit
    controller = await connected_controller(port, read_only=False)
    updates = []
    controller.subscribe(lambda key, state: updates.append((key, state)))
    await controller.set("relay", 1, TOGGLE)
    await asyncio.sleep(0.05)
    assert updates == [("relay:1", 0)]
    await controller.stop()


async def test_get_state_when_not_connected_raises_connection_error():
    with pytest.raises(ConnectionError):
        await DoipBackend("127.0.0.1", 1).get_state("relay", 1)
