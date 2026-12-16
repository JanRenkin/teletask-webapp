import pytest

from app import nbt
from tests.nbt_fixture import SAMPLE, build_nbt


def rooms(config):
    return {room.name: [(c.type, c.number, c.name) for c in room.components] for room in config.rooms}


def test_parses_rooms_outputs_moods_and_flags():
    assert rooms(nbt.parse(build_nbt(SAMPLE))) == {
        "Geen": [("relay", 3, "Garden")],
        "Kitchen": [("dimmer", 2, "Counter")],
        "Living": [("relay", 1, "Ceiling"), ("dimmer", 3, "Spots")],
        "Sferen": [("locmood", 1, "Evening")],
        "Algemene sferen": [("genmood", 1, "All off")],
        "Flags": [("flag", 3, "Away")],
    }


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"not an nbt file", "Not a PROSOFT .nbt file"),
        (build_nbt(SAMPLE, password=b"other"), "unexpected password"),
        (build_nbt({"settings.ini": SAMPLE["settings.ini"]}), "local.ini missing"),
    ],
)
def test_rejects_invalid_files(data, message):
    with pytest.raises(nbt.NbtError, match=message):
        nbt.parse(data)
