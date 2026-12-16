import asyncio
import contextlib
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config as config_module
from . import nbt
from . import view as view_module
from . import backends
from .controller import Controller, ReadOnlyError
from .protocol import OFF, ON, TOGGLE, Function

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))

HOST = os.getenv("TELETASK_HOST", "192.168.0.200")
PORT = int(os.getenv("TELETASK_PORT", "55957"))
BACKEND = os.getenv("TELETASK_BACKEND", "doip").lower()
BACKEND_MODULE = os.getenv("TELETASK_BACKEND_MODULE")
READ_ONLY = os.getenv("TELETASK_READ_ONLY", "true").lower() != "false"
CONFIG_PATH = Path(os.getenv("TELETASK_CONFIG", "config.yaml"))
VIEW_PATH = Path(os.getenv("TELETASK_VIEW", str(CONFIG_PATH.with_name("view.json"))))
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

config = config_module.load(CONFIG_PATH)
view = view_module.load(VIEW_PATH)
client = Controller(
    backends.create(BACKEND, BACKEND_MODULE, HOST, PORT),
    [(c.type, c.number) for c in config.components()],
    read_only=READ_ONLY,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await client.start()
    yield
    await client.stop()


app = FastAPI(title="TELETASK web", lifespan=lifespan)


class Command(BaseModel):
    action: Literal["on", "off", "toggle"] | None = None
    level: int | None = Field(default=None, ge=0, le=100)


@app.get("/api/state")
def state() -> dict:
    current = view.pruned(config)
    hidden, favourites = set(current.hidden), set(current.favourites)

    def describe(component: config_module.Component) -> dict:
        return {
            **component.model_dump(),
            "key": component.key,
            "state": client.states.get(component.key),
            "hidden": component.key in hidden,
            "favourite": component.key in favourites,
        }

    by_key = {c.key: c for c in config.components()}
    return {
        "connected": client.connected,
        "readOnly": client.read_only,
        "favourites": [describe(by_key[key]) for key in current.favourites],
        "rooms": [
            {"name": room.name, "components": [describe(c) for c in room.components]}
            for room in current.ordered_rooms(config)
        ],
    }


@app.put("/api/view")
def update_view(new_view: view_module.View) -> view_module.View:
    """Saves which components are hidden or favourite and the order of rooms and components."""
    global view
    pruned = new_view.pruned(config)
    try:
        view_module.save(pruned, VIEW_PATH)
    except OSError as error:
        raise HTTPException(500, f"Cannot write view settings: {error}") from error
    view = pruned
    client.notify("view", 0)
    return pruned


@app.post("/api/components/{type_}/{number}", status_code=204)
async def control(type_: str, number: int, command: Command) -> None:
    component = config.find(type_.lower(), number)
    if component is None:
        raise HTTPException(404, "Unknown component")
    try:
        await client.set(component.type, number, _state_byte(component.function, command))
    except ReadOnlyError as error:
        raise HTTPException(403, str(error)) from error
    except ConnectionError as error:
        raise HTTPException(503, str(error)) from error


@app.post("/api/config/nbt")
async def upload_nbt(request: Request) -> dict:
    """Replaces the config with the rooms, outputs, moods and flags of a PROSOFT .nbt export (raw body)."""
    global config
    data = await request.body()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large")
    try:
        new_config = nbt.parse(data)
    except nbt.NbtError as error:
        raise HTTPException(422, str(error)) from error
    try:
        config_module.save(new_config, CONFIG_PATH)
    except OSError as error:
        raise HTTPException(500, f"Cannot write config: {error}") from error
    config = new_config
    try:
        await client.replace_outputs([(c.type, c.number) for c in config.components()])
    except ConnectionError:
        pass  # states are read on the next (re)connect
    client.notify("config", 0)
    return {"rooms": len(config.rooms), "components": len(config.components())}


def _state_byte(function: Function, command: Command) -> int:
    if function == Function.DIMMER:
        if command.level is not None:
            return command.level
        if command.action in ("on", "off"):
            return 100 if command.action == "on" else 0
        raise HTTPException(422, "Dimmer needs a level or on/off")
    if command.action is None:
        raise HTTPException(422, "Action on/off/toggle required")
    return {"on": ON, "off": OFF, "toggle": TOGGLE}[command.action]


@app.websocket("/ws")
async def updates(websocket: WebSocket) -> None:
    await websocket.accept()
    queue: asyncio.Queue[tuple[str, int]] = asyncio.Queue()
    unsubscribe = client.subscribe(lambda key, value: queue.put_nowait((key, value)))
    try:
        while True:
            key, value = await queue.get()
            await websocket.send_text(json.dumps({"key": key, "state": value}))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        unsubscribe()
        with contextlib.suppress(Exception):
            await websocket.close()


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
