import asyncio
import logging
from collections.abc import Callable, Iterable

from .backends.base import Backend

log = logging.getLogger(__name__)

Listener = Callable[[str, int], None]


class ReadOnlyError(RuntimeError):
    pass


class Controller:
    """Tracks component states from a backend, fans out changes and enforces read-only mode for every backend."""

    def __init__(self, backend: Backend, components: Iterable[tuple[str, int]], read_only: bool = True) -> None:
        self.backend = backend
        self.components = list(components)
        self.read_only = read_only
        self.states: dict[str, int] = {}
        self._listeners: list[Listener] = []
        self._refreshing: asyncio.Task | None = None
        backend.on_state(self._on_state)
        backend.on_connection(self._on_connection)

    @property
    def connected(self) -> bool:
        return self.backend.connected

    def subscribe(self, listener: Listener) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def start(self) -> None:
        await self.backend.connect()

    async def stop(self) -> None:
        if self._refreshing:
            self._refreshing.cancel()
        await self.backend.close()

    async def set(self, type_: str, number: int, value: int) -> None:
        if self.read_only:
            raise ReadOnlyError("Control is disabled (TELETASK_READ_ONLY=true)")
        await self.backend.set_state(type_, number, value)

    async def replace_outputs(self, components: Iterable[tuple[str, int]]) -> None:
        self.components = list(components)
        self.states = {}
        if self.connected:
            await self.refresh()

    async def refresh(self) -> None:
        await self.backend.watch(self.components)
        for type_, number in self.components:
            value = await self.backend.get_state(type_, number)
            if value is not None:
                self._on_state(type_, number, value)

    def notify(self, key: str, state: int) -> None:
        for listener in list(self._listeners):
            listener(key, state)

    def _on_state(self, type_: str, number: int, value: int) -> None:
        key = f"{type_}:{number}"
        if self.states.get(key) != value:
            self.states[key] = value
            self.notify(key, value)

    def _on_connection(self, connected: bool) -> None:
        self.notify("connection", int(connected))
        if connected:
            self._refreshing = asyncio.create_task(self._refresh_after_connect())

    async def _refresh_after_connect(self) -> None:
        try:
            await self.refresh()
        except ConnectionError as error:
            log.warning("Reading states failed: %s", error)
