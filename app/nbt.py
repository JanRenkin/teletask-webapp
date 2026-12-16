"""Builds a config from a PROSOFT project export (.nbt): an 8-byte header followed by an encrypted ZIP archive."""

import io
import zipfile
import zlib

from .config import Component, Config, Room

# Fixed ZIP password embedded in PROSOFT's NbtFile.dll.
PASSWORD = b"p300"
HEADER_SIZE = 8
UNUSED_NAMES = {"", "<NOT USED>"}
FUNCTION_GROUPS = {"8": ("locmood", "Sferen"), "10": ("genmood", "Algemene sferen"), "15": ("flag", "Flags")}


class NbtError(ValueError):
    pass


def parse(data: bytes, password: bytes = PASSWORD) -> Config:
    if len(data) <= HEADER_SIZE or data[HEADER_SIZE : HEADER_SIZE + 2] != b"PK":
        raise NbtError("Not a PROSOFT .nbt file")
    try:
        with zipfile.ZipFile(io.BytesIO(data[HEADER_SIZE:])) as archive:
            settings = _read_lines(archive, "settings.ini", password)
            local = _read_lines(archive, "local.ini", password)
    except (zipfile.BadZipFile, zlib.error) as error:
        raise NbtError(f"Corrupt .nbt file: {error}") from error
    except RuntimeError as error:
        raise NbtError("Cannot decrypt .nbt file (unexpected password)") from error
    return _build(settings, local)


def _read_lines(archive: zipfile.ZipFile, name: str, password: bytes) -> list[list[str]]:
    try:
        raw = archive.read(name, pwd=password)
    except KeyError:
        raise NbtError(f"Incomplete .nbt file: {name} missing") from None
    return [line.lstrip("\ufeff").split(";") for line in raw.decode("utf-16", errors="replace").splitlines()]


def _build(settings: list[list[str]], local: list[list[str]]) -> Config:
    room_names = {int(f[1]): f[2].strip() for f in settings if len(f) > 2 and f[0] == "r" and f[1].isdigit()}
    outputs: dict[int, list[Component]] = {room_id: [] for room_id in sorted(room_names)}
    groups: dict[str, list[Component]] = {group: [] for _, group in FUNCTION_GROUPS.values()}

    for kind, room_field in (("1", 6), ("2", 7)):
        for f in local:
            if len(f) > room_field and f[0] == "+" and f[2] == kind and f[4].strip() not in UNUSED_NAMES:
                component = Component(type="relay" if kind == "1" else "dimmer", number=int(f[3]), name=f[4].strip())
                outputs.setdefault(int(f[room_field]), []).append(component)

    for f in local:
        if len(f) > 3 and f[0] == "F" and f[1] in FUNCTION_GROUPS and f[3].strip() not in UNUSED_NAMES:
            type_, group = FUNCTION_GROUPS[f[1]]
            groups[group].append(Component(type=type_, number=int(f[2]) & 0xFFFF, name=f[3].strip()))

    rooms = [
        Room(name=room_names.get(room_id, f"Room {room_id}"), components=components)
        for room_id, components in outputs.items()
        if components
    ]
    return Config(rooms=rooms + [Room(name=name, components=c) for name, c in groups.items() if c])
