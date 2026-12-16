import asyncio
import contextlib
import logging
from collections.abc import Iterable

from .. import protocol
from ..protocol import Command, Function
from .base import Backend

log = logging.getLogger(__name__)


class DoipBackend(Backend):
    """TELETASK DoIP binary API over TCP: one connection, keep-alive and reconnect on failure."""

    def __init__(
        self,
        host: str,
        port: int,
        keep_alive_seconds: float = 120,
        ack_timeout: float = 2.0,
        state_timeout: float = 2.0,
    ) -> None:
        super().__init__()
        self.host = host
        self.port = port
        self.keep_alive_seconds = keep_alive_seconds
        self.ack_timeout = ack_timeout
        self.state_timeout = state_timeout
        self._writer: asyncio.StreamWriter | None = None
        self._send_lock = asyncio.Lock()
        self._ack = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._pending: dict[tuple[Function, int], list[asyncio.Future[int]]] = {}

    async def connect(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def watch(self, components: Iterable[tuple[str, int]]) -> None:
        for function in sorted({_function(type_) for type_, _ in components}):
            await self._send(protocol.log(function, True))

    async def get_state(self, type_: str, number: int) -> int | None:
        key = (_function(type_), number)
        future: asyncio.Future[int] = asyncio.get_running_loop().create_future()
        self._pending.setdefault(key, []).append(future)
        try:
            await self._send(protocol.get(*key))
            return await asyncio.wait_for(future, self.state_timeout)
        except TimeoutError:
            log.warning("No state received for %s %s", type_, number)
            return None
        finally:
            waiting = self._pending.get(key, [])
            if future in waiting:
                waiting.remove(future)

    async def set_state(self, type_: str, number: int, value: int) -> None:
        await self._send(protocol.set_state(_function(type_), number, value))

    async def _run(self) -> None:
        delay = 1.0
        while True:
            try:
                reader, self._writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), timeout=5
                )
                log.info("Connected to TELETASK at %s:%s", self.host, self.port)
                delay = 1.0
                reading = asyncio.create_task(self._read(reader))
                keeping_alive = asyncio.create_task(self._keep_alive())
                self.set_connected(True)
                try:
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
                    for future in self._pending.pop((event.function, event.number), []):
                        if not future.done():
                            future.set_result(event.state)
                    self.emit_state(event.function.name.lower(), event.number, event.state)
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
        self.set_connected(False)
        if self._writer:
            self._writer.close()
            with contextlib.suppress(Exception):
                await self._writer.wait_closed()
            self._writer = None


def _function(type_: str) -> Function:
    return Function[type_.upper()]
