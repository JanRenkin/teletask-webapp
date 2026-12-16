"""Template for your own backend.

Copy this file outside the app (e.g. ``backend/my_backend.py``), implement the methods and start the app with
``TELETASK_BACKEND=custom`` and ``TELETASK_BACKEND_MODULE=my_backend:MyBackend``. The class is created without
arguments, so read your own settings (host, credentials, ...) from environment variables.
"""

from collections.abc import Iterable

from app.backends.base import Backend


class CustomBackend(Backend):
    async def connect(self) -> None:
        # Open the connection (or start a background task that keeps it open), then call self.set_connected(True).
        # Call self.emit_state(type_, number, value) whenever the unit reports a change.
        raise NotImplementedError("Implement connect() in your own backend")

    async def close(self) -> None:
        raise NotImplementedError("Implement close() in your own backend")

    async def get_state(self, type_: str, number: int) -> int | None:
        raise NotImplementedError("Implement get_state() in your own backend")

    async def set_state(self, type_: str, number: int, value: int) -> None:
        raise NotImplementedError("Implement set_state() in your own backend")

    async def watch(self, components: Iterable[tuple[str, int]]) -> None:
        # Optional: subscribe to change notifications for these components.
        pass
