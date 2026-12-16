"""Fake TELETASK central unit for development: answers LOG/GET/SET/KEEP_ALIVE like a MICROS+.

Run: python -m app.simulator [port]
"""

import asyncio
import logging
import sys

from . import protocol
from .protocol import Command, Function

log = logging.getLogger("simulator")


class Simulator:
    def __init__(self) -> None:
        self.states: dict[tuple[Function, int], int] = {}
        self.received: list[tuple[int, bytes]] = []
        self._clients: list[asyncio.StreamWriter] = []

    async def serve(self, host: str = "127.0.0.1", port: int = 55957) -> asyncio.Server:
        return await asyncio.start_server(self._handle, host, port)

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._clients.append(writer)
        parser = protocol.Parser()
        try:
            while data := await reader.read(1024):
                for item in parser.feed(data):
                    if item != "ack":
                        await self._on_command(writer, *item)
        finally:
            self._clients.remove(writer)
            writer.close()

    async def _on_command(self, writer: asyncio.StreamWriter, command: int, payload: bytes) -> None:
        self.received.append((command, payload))
        writer.write(bytes([protocol.ACK]))
        if command in (Command.GET, Command.SET):
            function, number = Function(payload[1]), (payload[2] << 8) | payload[3]
            if command == Command.SET:
                self.states[(function, number)] = self._apply(function, number, payload[4])
                log.info("SET %s %s -> %s", function.name, number, self.states[(function, number)])
                for client in self._clients:
                    client.write(protocol.event(function, number, self.states[(function, number)]))
            else:
                writer.write(protocol.event(function, number, self.states.get((function, number), 0)))
        await writer.drain()

    def _apply(self, function: Function, number: int, state: int) -> int:
        if state == protocol.TOGGLE:
            current = self.states.get((function, number), 0)
            return protocol.OFF if current else protocol.ON
        return state


async def main(port: int) -> None:
    logging.basicConfig(level=logging.INFO)
    server = await Simulator().serve("0.0.0.0", port)
    log.info("Simulator listening on %s", port)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 55957))
