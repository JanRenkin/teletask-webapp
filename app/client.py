import asyncio
import contextlib
import logging
from collections.abc import Callable, Iterable

from . import protocol
from .protocol import Command, Function

log = logging.getLogger(__name__)

Listener = Callable[[str, int], None]


class ReadOnlyError(RuntimeError):
    pass


class TeletaskClient:
    """Keeps one TCP connection to the central unit, tracks output states and reconnects on failure."""

    def __init__(
        self,
        host: str,
        port: int,
        outputs: Iterable[tuple[Function, int]],
        read_only: bool = True,
        keep_alive_seconds: float = 120,
        ack_timeout: float = 2.0,
    ) -> None:
        self.host = host
        self.port = port
        self.outputs = list(outputs)
        self.read_only = read_only
        self.keep_alive_seconds = keep_alive_seconds
        self.ack_timeout = ack_timeout
        self.states: dict[str, int] = {}
        self.connected = False
        self._listeners: list[Listener] = []
        self._writer: asyncio.StreamWriter | None = None
        self._send_lock = asyncio.Lock()
        self._ack = asyncio.Event()
        self._task: asyncio.Task | None = None

    def subscribe(self, listener: Listener) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def set(self, function: Function, number: int, state: int) -> None:
        if self.read_only:
            raise ReadOnlyError("Control is disabled (TELETASK_READ_ONLY=true)")
        await self._send(protocol.set_state(function, number, state))

    async def replace_outputs(self, outputs: Iterable[tuple[Function, int]]) -> None:
        self.outputs = list(outputs)
        self.states = {}
        if self.connected:
            await self.refresh()

    async def refresh(self) -> None:
        for function in sorted({f for f, _ in self.outputs}):
            await self._send(protocol.log(function, True))
        for function, number in self.outputs:
            await self._send(protocol.get(function, number))

    async def _run(self) -> None:
        delay = 1.0
        while True:
            try:
                reader, self._writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), timeout=5
                )
                log.info("Connected to TELETASK at %s:%s", self.host, self.port)
                self._set_connected(True)
                delay = 1.0
                reading = asyncio.create_task(self._read(reader))
                keeping_alive = asyncio.create_task(self._keep_alive())
                try:
                    await self.refresh()
                    done, _ = await asyncio.wait(
                        {reading, keeping_alive}, return_when=asyncio.FIRST_COMPLETED
                    )
                    for task in done:
                        task.result()
                finally:
                    reading.cancel()
                    keeping_alive.cancel()
            except asyncio.CancelledError:
                await self._close()
                raise
            except Exception as error:  # noqa: BLE001 - any failure means: reconnect
                log.warning("TELETASK connection lost: %s", error)
            await self._close()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)

    async def _read(self, reader: asyncio.StreamReader) -> None:
        parser = protocol.Parser()
        while data := await reader.read(1024):
            for item in parser.feed(data):
                if item == "ack":
                    self._ack.set()
                    continue
                command, payload = item
                if command == Command.EVENT and (event := protocol.parse_event(payload)):
                    self._update(f"{event.function.name.lower()}:{event.number}", event.state)
        raise ConnectionError("Connection closed by central unit")

    async def _keep_alive(self) -> None:
        while True:
            await asyncio.sleep(self.keep_alive_seconds)
            await self._send(protocol.keep_alive())

    async def _send(self, message: bytes) -> None:
        async with self._send_lock:
            if not self._writer or not self.connected:
                raise ConnectionError("Not connected to central unit")
            self._ack.clear()
            self._writer.write(message)
            await self._writer.drain()
            try:
                await asyncio.wait_for(self._ack.wait(), self.ack_timeout)
            except TimeoutError:
                log.warning("No acknowledge for %s", message.hex(" "))

    async def _close(self) -> None:
        self._set_connected(False)
        if self._writer:
            self._writer.close()
            with contextlib.suppress(Exception):
                await self._writer.wait_closed()
            self._writer = None

    def _set_connected(self, connected: bool) -> None:
        if self.connected != connected:
            self.connected = connected
            self.notify("connection", int(connected))

    def _update(self, key: str, state: int) -> None:
        self.states[key] = state
        self.notify(key, state)

    def notify(self, key: str, state: int) -> None:
        for listener in list(self._listeners):
            listener(key, state)
