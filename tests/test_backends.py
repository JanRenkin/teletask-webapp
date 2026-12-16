import asyncio

import pytest

from app.backends import BackendError, create, load_class
from app.backends.base import ON, TOGGLE, Backend
from app.backends.custom_example import CustomBackend
from app.backends.doip import DoipBackend
from app.controller import Controller, ReadOnlyError


class FakeBackend(Backend):
    def __init__(self) -> None:
        super().__init__()
        self.values = {("relay", 1): ON}
        self.sent: list[tuple[str, int, int]] = []
        self.watched: list[tuple[str, int]] = []

    async def connect(self) -> None:
        self.set_connected(True)

    async def close(self) -> None:
        self.set_connected(False)

    async def get_state(self, type_, number):
        return self.values.get((type_, number))

    async def set_state(self, type_, number, value):
        self.sent.append((type_, number, value))
        self.emit_state(type_, number, value)

    async def watch(self, components):
        self.watched = list(components)


class NotABackend:
    pass


def test_doip_is_created_with_host_and_port():
    backend = create("doip", None, "127.0.0.1", 1234)
    assert isinstance(backend, DoipBackend)
    assert (backend.host, backend.port) == ("127.0.0.1", 1234)


def test_custom_backend_is_loaded_by_import_path():
    assert isinstance(create("custom", "tests.test_backends:FakeBackend"), FakeBackend)


@pytest.mark.parametrize(
    ("name", "module", "message"),
    [
        ("custom", None, "needs TELETASK_BACKEND_MODULE"),
        ("custom", "tests.test_backends", "expected package.module:ClassName"),
        ("custom", "tests.missing_module:FakeBackend", "Cannot load backend"),
        ("custom", "tests.test_backends:Missing", "Cannot load backend"),
        ("custom", "tests.test_backends:NotABackend", "is not a subclass"),
        ("knx", None, "Unknown TELETASK_BACKEND"),
    ],
)
def test_invalid_backend_settings_are_rejected(name, module, message):
    with pytest.raises(BackendError, match=message):
        create(name, module)


async def test_example_stub_is_not_implemented():
    backend = load_class("app.backends.custom_example:CustomBackend")()
    assert isinstance(backend, CustomBackend)
    with pytest.raises(NotImplementedError):
        await backend.connect()


async def test_read_only_blocks_set_state_for_any_backend():
    backend = FakeBackend()
    controller = Controller(backend, [("relay", 1)], read_only=True)
    with pytest.raises(ReadOnlyError):
        await controller.set("relay", 1, TOGGLE)
    assert backend.sent == []


async def test_controller_reads_states_after_connect_and_forwards_events():
    backend = FakeBackend()
    controller = Controller(backend, [("relay", 1), ("flag", 2)], read_only=False)
    updates = []
    controller.subscribe(lambda key, value: updates.append((key, value)))
    await controller.start()
    await asyncio.sleep(0)
    assert backend.watched == [("relay", 1), ("flag", 2)]
    assert controller.states == {"relay:1": ON}
    await controller.set("flag", 2, ON)
    assert backend.sent == [("flag", 2, ON)]
    assert controller.states["flag:2"] == ON
    assert updates == [("connection", 1), ("relay:1", ON), ("flag:2", ON)]
    await controller.stop()
