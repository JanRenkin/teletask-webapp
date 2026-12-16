import logging
from pathlib import Path

import yaml
from pydantic import BaseModel, field_validator

from .protocol import FUNCTION_BY_NAME, Function


class Component(BaseModel):
    type: str
    number: int
    name: str

    @field_validator("type")
    @classmethod
    def known_type(cls, value: str) -> str:
        value = value.lower()
        if value not in FUNCTION_BY_NAME:
            raise ValueError(f"Unknown type '{value}', expected one of {sorted(FUNCTION_BY_NAME)}")
        return value

    @property
    def function(self) -> Function:
        return FUNCTION_BY_NAME[self.type]

    @property
    def key(self) -> str:
        return f"{self.type}:{self.number}"


class Room(BaseModel):
    name: str
    components: list[Component] = []


class Config(BaseModel):
    rooms: list[Room] = []

    def components(self) -> list[Component]:
        return [c for room in self.rooms for c in room.components]

    def find(self, type_: str, number: int) -> Component | None:
        return next((c for c in self.components() if c.type == type_ and c.number == number), None)


log = logging.getLogger(__name__)


def load(path: Path) -> Config:
    if not path.exists():
        create_missing(path, lambda: save(Config(), path))
        return Config()
    return Config.model_validate(yaml.safe_load(path.read_text()) or {})


def save(config: Config, path: Path) -> None:
    # Written in place (no temp file + rename) so it also works for a single-file Docker bind mount.
    path.write_text(yaml.safe_dump(config.model_dump(), allow_unicode=True, sort_keys=False))


def create_missing(path: Path, write) -> None:
    """Creates an empty settings file so a fresh data directory needs no manual setup."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write()
    except OSError as error:
        log.warning("Cannot create %s: %s", path, error)
