"""Vendor-neutral interface between the web app and a home automation central unit."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable

TYPES = ("relay", "dimmer", "locmood", "timedmood", "genmood", "flag")
ON, OFF, TOGGLE = 255, 0, 103

StateListener = Callable[[str, int, int], None]
ConnectionListener = Callable[[bool], None]


class Backend(ABC):
    """Transport to a central unit.

    Components are addressed by ``(type, number)``, with ``type`` one of :data:`TYPES`.
    Values: relays, moods and flags use ``ON`` (255) / ``OFF`` (0), and ``set_state`` may also receive
    ``TOGGLE`` (103); dimmers use 0-100.

    Push state changes with :meth:`emit_state` and the connection status with :meth:`set_connected`.
    After every (re)connect the app calls :meth:`watch` and then :meth:`get_state` for each component.
    Read-only mode is enforced by the app: ``set_state`` is never called while it is on.
    """

    def __init__(self) -> None:
        self.connected = False
        self._state_listeners: list[StateListener] = []
        self._connection_listeners: list[ConnectionListener] = []

    @abstractmethod
    async def connect(self) -> None:
        """Start talking to the unit. Return quickly; keep (re)connecting in the background if needed."""

    @abstractmethod
    async def close(self) -> None:
        """Stop all background work and close the connection."""

    @abstractmethod
    async def get_state(self, type_: str, number: int) -> int | None:
        """Return the current value, or None when unknown. Raise ConnectionError when not connected."""

    @abstractmethod
    async def set_state(self, type_: str, number: int, value: int) -> None:
        """Switch a component. Raise ConnectionError when not connected."""

    async def watch(self, components: Iterable[tuple[str, int]]) -> None:
        """Subscribe to push events for these components (optional; called after every (re)connect)."""

    def on_state(self, listener: StateListener) -> Callable[[], None]:
        self._state_listeners.append(listener)
        return lambda: self._state_listeners.remove(listener)

    def on_connection(self, listener: ConnectionListener) -> Callable[[], None]:
        self._connection_listeners.append(listener)
        return lambda: self._connection_listeners.remove(listener)

    def emit_state(self, type_: str, number: int, value: int) -> None:
        for listener in list(self._state_listeners):
            listener(type_, number, value)

    def set_connected(self, connected: bool) -> None:
        if self.connected != connected:
            self.connected = connected
            for listener in list(self._connection_listeners):
                listener(connected)
