"""Builds synthetic .nbt files: an 8-byte header plus a ZIP with ZipCrypto-encrypted, stored entries."""

import struct
import zlib

HEADER = bytes.fromhex("4b264e0400000e03")


class _ZipCrypto:
    def __init__(self, password: bytes) -> None:
        self.keys = [0x12345678, 0x23456789, 0x34567890]
        for byte in password:
            self._update(byte)

    @staticmethod
    def _crc(crc: int, byte: int) -> int:
        return zlib.crc32(bytes([byte]), crc ^ 0xFFFFFFFF) ^ 0xFFFFFFFF

    def _update(self, byte: int) -> None:
        k0, k1, k2 = self.keys
        k0 = self._crc(k0, byte)
        k1 = ((k1 + (k0 & 0xFF)) * 134775813 + 1) & 0xFFFFFFFF
        k2 = self._crc(k2, k1 >> 24)
        self.keys = [k0, k1, k2]

    def encrypt(self, data: bytes) -> bytes:
        out = bytearray()
        for byte in data:
            temp = (self.keys[2] | 2) & 0xFFFF
            out.append(byte ^ (((temp * (temp ^ 1)) >> 8) & 0xFF))
            self._update(byte)
        return bytes(out)


def build_nbt(entries: dict[str, str], password: bytes = b"p300") -> bytes:
    local, central = bytearray(), bytearray()
    for name, text in entries.items():
        data = text.encode("utf-16")
        crc = zlib.crc32(data)
        encrypted = _ZipCrypto(password).encrypt(bytes(11) + bytes([crc >> 24]) + data)
        offset = len(local)
        fields = struct.pack("<HHHHHIIIHH", 20, 1, 0, 0, 0, crc, len(encrypted), len(data), len(name), 0)
        local += b"PK\x03\x04" + fields + name.encode() + encrypted
        central += b"PK\x01\x02" + struct.pack("<H", 20) + fields + struct.pack("<HHHII", 0, 0, 0, 0, offset)
        central += name.encode()
    end = struct.pack("<4sHHHHIIH", b"PK\x05\x06", 0, 0, len(entries), len(entries), len(central), len(local), 0)
    return HEADER + bytes(local) + bytes(central) + end


SETTINGS = "r;0;Geen;0;0;0;0;0;0;\nr;1;Kitchen;0;0;0;0;0;0;\nr;2;Living;0;0;0;0;0;0;\n"
LOCAL = "\n".join([
    "+;0;1;1;Ceiling;2;2;0;False",
    "+;1;1;2;<NOT USED>;0;0;0;False",
    "+;2;1;3;Garden;2;0;0;False",
    "+;0;2;2;Counter;0;2;1;0",
    "+;1;2;3;Spots;0;2;2;0",
    "+;2;2;4;<NOT USED>;0;0;0;0",
    "F;8;1;Evening;True;True;",
    "F;10;17432577;All off;1;False;",
    "F;15;3;Away;1;",
    "F;3;1;Ignored function;1;",
])
SAMPLE = {"settings.ini": SETTINGS, "local.ini": LOCAL}
