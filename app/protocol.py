"""TELETASK DoIP binary protocol (MICROS+ / PROSOFT 3.1+).

Frame layout: STX | LEN | CMD | payload... | CHK
LEN counts every byte except the checksum; CHK is the sum of all preceding bytes modulo 256.
The unit answers each command with a single ACK byte (0x0A) and reports state changes as EVENT frames.
"""

from dataclasses import dataclass
from enum import IntEnum

STX = 0x02
ACK = 0x0A
CENTRAL_UNIT = 1


class Command(IntEnum):
    LOG = 3
    GET = 6
    SET = 7
    GROUP_GET = 9
    KEEP_ALIVE = 11
    EVENT = 16


class Function(IntEnum):
    RELAY = 1
    DIMMER = 2
    LOCMOOD = 8
    TIMEDMOOD = 9
    GENMOOD = 10
    FLAG = 15


ON = 255
OFF = 0
TOGGLE = 103

FUNCTION_BY_NAME = {f.name.lower(): f for f in Function}


@dataclass(frozen=True)
class Event:
    function: Function
    number: int
    state: int


def checksum(data: bytes) -> int:
    return sum(data) & 0xFF


def frame(command: Command, payload: bytes = b"") -> bytes:
    body = bytes([STX, 3 + len(payload), command]) + payload
    return body + bytes([checksum(body)])


def _output(function: Function, number: int) -> bytes:
    if not 0 < number <= 0xFFFF:
        raise ValueError(f"Invalid output number {number}")
    return bytes([CENTRAL_UNIT, function, number >> 8, number & 0xFF])


def get(function: Function, number: int) -> bytes:
    return frame(Command.GET, _output(function, number))


def set_state(function: Function, number: int, state: int) -> bytes:
    if not 0 <= state <= 255:
        raise ValueError(f"Invalid state {state}")
    return frame(Command.SET, _output(function, number) + bytes([state]))


def log(function: Function, enabled: bool = True) -> bytes:
    return frame(Command.LOG, bytes([function, ON if enabled else OFF]))


def keep_alive() -> bytes:
    return frame(Command.KEEP_ALIVE, bytes([CENTRAL_UNIT]))


def event(function: Function, number: int, state: int) -> bytes:
    return frame(Command.EVENT, _output(function, number) + bytes([0, state]))


class Parser:
    """Incrementally splits a TCP byte stream into ACKs and frames."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[str | tuple[int, bytes]]:
        """Returns 'ack' markers and (command, payload) tuples; corrupt bytes are skipped."""
        self._buffer.extend(data)
        results: list[str | tuple[int, bytes]] = []
        while self._buffer:
            first = self._buffer[0]
            if first == ACK:
                del self._buffer[0]
                results.append("ack")
            elif first == STX:
                if len(self._buffer) < 2:
                    break
                length = self._buffer[1]
                if length < 3:
                    del self._buffer[0]
                    continue
                if len(self._buffer) < length + 1:
                    break
                raw = bytes(self._buffer[: length + 1])
                if checksum(raw[:-1]) != raw[-1]:
                    del self._buffer[0]
                    continue
                del self._buffer[: length + 1]
                results.append((raw[2], raw[3:-1]))
            else:
                del self._buffer[0]
        return results


def parse_event(payload: bytes) -> Event | None:
    """EVENT payload: CU | FNC | NUM_HI | NUM_LO | ERR | STATE [...]"""
    if len(payload) < 6:
        return None
    try:
        function = Function(payload[1])
    except ValueError:
        return None
    return Event(function, (payload[2] << 8) | payload[3], payload[5])
