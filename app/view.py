"""View customisation (hidden components, favourites, ordering), stored apart from the config so it survives .nbt uploads.

Components are keyed by `type:number`, rooms by name. Entries for unknown components or rooms are ignored.
"""

import json
from pathlib import Path

from pydantic import BaseModel

from .config import Config, Room, create_missing


class View(BaseModel):
    hidden: list[str] = []
    favourites: list[str] = []
    rooms: list[str] = []
    components: list[str] = []

    def pruned(self, config: Config) -> "View":
        keys = {c.key for c in config.components()}
        names = {room.name for room in config.rooms}
        return View(
            hidden=_unique(k for k in self.hidden if k in keys),
            favourites=_unique(k for k in self.favourites if k in keys),
            rooms=_unique(n for n in self.rooms if n in names),
            components=_unique(k for k in self.components if k in keys),
        )

    def ordered_rooms(self, config: Config) -> list[Room]:
        rooms = sorted(config.rooms, key=_position(self.rooms, lambda room: room.name))
        component_position = _position(self.components, lambda component: component.key)
        return [Room(name=room.name, components=sorted(room.components, key=component_position)) for room in rooms]


def load(path: Path) -> View:
    if not path.exists():
        create_missing(path, lambda: save(View(), path))
        return View()
    return View.model_validate_json(path.read_text())


def save(view: View, path: Path) -> None:
    path.write_text(json.dumps(view.model_dump(), indent=2))


def _unique(values) -> list[str]:
    return list(dict.fromkeys(values))


def _position(order: list[str], key):
    index = {value: i for i, value in enumerate(order)}
    # Unknown items keep their config order after the ordered ones (sorted() is stable).
    return lambda item: index.get(key(item), len(index))
