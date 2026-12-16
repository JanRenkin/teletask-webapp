# TELETASK web

Small, phone-friendly web app to control a TELETASK DoIP central unit (tested protocol: MICROS+, PROSOFT 4.0)
over its binary API on TCP port 55957. It covers relays, dimmers, moods (local, timed, general) and flags.

- FastAPI server with a pluggable backend; the built-in `doip` backend keeps one TCP connection to the unit, subscribes to events (`LOG`) and reads initial states (`GET`).
- The browser UI shows compact tiles (tap to switch, amber = on, slim slider for dimmers) and gets live updates over a WebSocket; add it to your phone's home screen for an app-like experience.
- **Read-only by default:** `SET` commands are refused by the server until `TELETASK_READ_ONLY=false`.

## Install on Ubuntu

1. Install Docker with the compose plugin, and allow your user to run it (log out and in afterwards):
   ```bash
   curl -fsSL https://get.docker.com | sh      # or: sudo apt install docker.io docker-compose-v2
   sudo usermod -aG docker $USER
   ```
2. Copy the code from your Mac (or `git clone` it once it's pushed somewhere):
   ```bash
   rsync -av --exclude .venv --exclude .git --exclude data ./ user@<ubuntu-ip>:~/teletask-web/
   ```
3. On the Ubuntu machine, create your settings and edit them (unit IP, web port):
   ```bash
   cd ~/teletask-web && cp .env.example .env && nano .env
   ```
4. Start it: `docker compose up -d --build`. The status in `docker compose ps` turns `healthy` after a few seconds.
5. Open `http://<ubuntu-ip>:<WEB_PORT>` on your phone (same LAN). In the **⋯** menu, tap **Upload .nbt…** to
   load your PROSOFT project, then **Edit view** to customise it.
6. Enable switching: set `TELETASK_READ_ONLY=false` in `.env`, then run `docker compose up -d`.
7. Maintain it:
   - Update: copy the code again (step 2), then run `docker compose up -d --build`.
   - Logs: `docker compose logs -f`.
   - Backup: copy `./data`, which holds `config.yaml` and `view.json`.

All state lives in `./data`, which is mounted at `/data`. Missing files are created empty on startup.
The entrypoint creates `/data`, chowns it to the unprivileged `app` user and then drops root, which works no
matter who owns the host directory (a compose `user:` would break when Docker creates `./data` as root).

| Variable (`.env`)    | Default         | Meaning                                 |
|----------------------|-----------------|-----------------------------------------|
| `TELETASK_HOST`      | `192.168.0.200` | IP of the central unit                  |
| `TELETASK_PORT`      | `55957`         | DoIP API port                           |
| `TELETASK_READ_ONLY` | `true`          | `false` allows switching outputs        |
| `TELETASK_BACKEND`   | `doip`          | `doip` or `custom` (see below)          |
| `TELETASK_BACKEND_MODULE` |            | `package.module:ClassName` for `custom` |
| `WEB_PORT`           | `8080`          | Port of the web UI on the host          |

`TELETASK_CONFIG` (`/data/config.yaml`) and `TELETASK_VIEW` (`/data/view.json`) point at the data directory
and normally don't need changing.

### Load the config from a PROSOFT project (.nbt)

Tap **⋯ → Upload .nbt…** in the web UI and pick the project export from PROSOFT. The server reads the rooms,
relays, dimmers, local moods, general moods and flags from it, overwrites `data/config.yaml` and reloads
immediately: it reads the states of the new components (`LOG`/`GET` only) and refreshes every open browser.
No container restart is needed. Outputs are grouped per room; moods and flags go to `Sferen`,
`Algemene sferen` and `Flags`. Unused outputs (`<NOT USED>`) are skipped. Edit `data/config.yaml` afterwards to
rename, reorder or remove components (a new upload overwrites those edits).

The API is `POST /api/config/nbt` with the file as raw body, e.g.
`curl --data-binary @project.nbt http://<ubuntu-ip>:8080/api/config/nbt`. A file that is not a PROSOFT export
or that cannot be decrypted is rejected with `422` and the current config is kept.

### Customise the view

Tap **⋯ → Edit view** to customise what every phone and browser shows (the settings are stored on the server):

- 👁 hides a component (🙈 shows it again; hidden components stay visible, dimmed, in edit mode only).
  Rooms with only hidden components disappear.
- ☆/★ adds or removes a component from the **Favourites** section at the top.
- ↑/↓ next to a room title moves the room, ↑/↓ on a card moves the component within its room or in Favourites.

Tap **Done** to return to the normal view. Changes are pushed live to every open browser.
Switches are disabled while editing, so you can't trigger an output by accident.

The settings live in `data/view.json`, separate from the config, and are keyed by `type:number` (e.g. `relay:12`)
and room name. They survive a new .nbt upload. New components are shown at the end of their room, and settings
for components that no longer exist are ignored. The API is `PUT /api/view` with
`{"hidden": [...], "favourites": [...], "rooms": [...], "components": [...]}`.

There is no login: only expose it on your home LAN (use a VPN for remote access).

## Custom backend

To wire in your own client for the unit, implement `app.backends.base.Backend` (vendor-neutral) and select it
with `TELETASK_BACKEND=custom`. Start from the stub in `app/backends/custom_example.py`.

| Method                                 | Does                                                                |
|----------------------------------------|---------------------------------------------------------------------|
| `async connect()` / `async close()`    | Start (keep reconnecting in the background) / stop                  |
| `async get_state(type, number)`        | Current value or `None`                                             |
| `async set_state(type, number, value)` | Switch; never called in read-only mode                              |
| `async watch(components)`              | Optional: subscribe to changes for `[(type, number), ...]`          |
| `self.emit_state(type, number, value)` | Call when the unit reports a change; pushed live to every browser   |
| `self.set_connected(bool)`             | Call on (re)connect/disconnect; after a connect the app calls `watch` and `get_state` for all components |

Types are `relay`, `dimmer`, `locmood`, `timedmood`, `genmood` and `flag`. Values: `255` on, `0` off, `103`
toggle (only in `set_state`), dimmers `0`-`100`. Raise `ConnectionError` when the unit is unreachable. The class
is created without arguments, so read its own settings from environment variables.

With Docker, put the module in `./backend` (e.g. `./backend/my_backend.py` with `class MyBackend(Backend)`),
uncomment the `./backend:/plugins:ro` volume in `docker-compose.yml` (`/plugins` is on `PYTHONPATH`), and set in `.env`:

```bash
TELETASK_BACKEND=custom
TELETASK_BACKEND_MODULE=my_backend:MyBackend
```

Then run `docker compose up -d`. Locally, make the module importable (e.g. `PYTHONPATH=backend`).

## Develop locally against the simulator

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m app.simulator 55958 &
TELETASK_HOST=127.0.0.1 TELETASK_PORT=55958 TELETASK_READ_ONLY=false .venv/bin/uvicorn app.main:app --port 8099
.venv/bin/pytest
```

## Protocol notes

Frame: `STX(02) LEN CMD payload CHK`, where `LEN` excludes the checksum and `CHK` is the byte sum modulo 256.
Output numbers are 2 bytes (MICROS+). The unit acknowledges each command with `0A`.

| Command    | Code | Payload                         |
|------------|------|---------------------------------|
| LOG        | 3    | `FNC 255/0`                     |
| GET        | 6    | `01 FNC NUM_HI NUM_LO`          |
| SET        | 7    | `01 FNC NUM_HI NUM_LO STATE`    |
| KEEP ALIVE | 11   | `01`                            |
| EVENT      | 16   | `01 FNC NUM_HI NUM_LO ERR STATE` |

Functions: relay 1, dimmer 2, local mood 8, timed mood 9, general mood 10, flag 15.
States: on 255, off 0, toggle 103; dimmers 0-100.
Based on the open-source [xhibit/Teletask-api](https://github.com/xhibit/Teletask-api) MICROS+ implementation.
