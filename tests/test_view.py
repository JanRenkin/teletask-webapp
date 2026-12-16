import json

from app import main
from app.config import Component, Config, Room
from app.view import View
from tests.nbt_fixture import LOCAL, SAMPLE, build_nbt

CONFIG = Config(rooms=[
    Room(name="Kitchen", components=[Component(type="relay", number=1, name="A"), Component(type="dimmer", number=2, name="B")]),
    Room(name="Living", components=[Component(type="relay", number=3, name="C")]),
])


def layout(rooms):
    return [(room.name, [c.key for c in room.components]) for room in rooms]


def test_orders_rooms_and_components_and_keeps_new_ones_last():
    view = View(rooms=["Living"], components=["dimmer:2"])
    assert layout(view.ordered_rooms(CONFIG)) == [("Living", ["relay:3"]), ("Kitchen", ["dimmer:2", "relay:1"])]


def test_prunes_settings_of_unknown_components_and_rooms():
    view = View(hidden=["relay:3", "relay:99"], favourites=["relay:1", "relay:1", "flag:7"], rooms=["Gone", "Kitchen"])
    assert view.pruned(CONFIG) == View(hidden=["relay:3"], favourites=["relay:1"], rooms=["Kitchen"])


async def test_saved_view_is_applied_broadcast_and_survives_new_upload(app_on_simulator, tmp_path):
    http, _, _ = app_on_simulator
    await http.post("/api/config/nbt", content=build_nbt(SAMPLE))
    updates = []
    main.client.subscribe(lambda key, value: updates.append(key))

    response = await http.put("/api/view", json={
        "hidden": ["relay:3", "relay:99"],
        "favourites": ["dimmer:3", "flag:3"],
        "rooms": ["Living", "Kitchen"],
        "components": ["dimmer:3", "relay:1"],
    })

    assert response.status_code == 200
    assert "view" in updates
    assert json.loads((tmp_path / "view.json").read_text())["hidden"] == ["relay:3"]
    state = (await http.get("/api/state")).json()
    assert [c["key"] for c in state["favourites"]] == ["dimmer:3", "flag:3"]
    assert [(r["name"], [c["key"] for c in r["components"]]) for r in state["rooms"][:2]] == [
        ("Living", ["dimmer:3", "relay:1"]),
        ("Kitchen", ["dimmer:2"]),
    ]
    assert next(c for r in state["rooms"] for c in r["components"] if c["key"] == "relay:3")["hidden"]

    extended = {**SAMPLE, "local.ini": LOCAL + "\n+;3;1;9;Porch;2;2;0;False"}
    await http.post("/api/config/nbt", content=build_nbt(extended))

    living = next(r for r in (await http.get("/api/state")).json()["rooms"] if r["name"] == "Living")
    assert [(c["key"], c["hidden"]) for c in living["components"]] == [
        ("dimmer:3", False), ("relay:1", False), ("relay:9", False),
    ]


def test_loading_from_a_fresh_data_directory_creates_empty_files(tmp_path):
    from app import config, view

    assert config.load(tmp_path / "data" / "config.yaml") == Config()
    assert view.load(tmp_path / "data" / "view.json") == View()
    assert config.load(tmp_path / "data" / "config.yaml") == Config()
    assert view.load(tmp_path / "data" / "view.json") == View()
    assert sorted(p.name for p in (tmp_path / "data").iterdir()) == ["config.yaml", "view.json"]
