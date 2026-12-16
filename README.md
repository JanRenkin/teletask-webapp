# TELETASK web

Small, phone-friendly web app to control a TELETASK DoIP central unit (tested protocol: MICROS+, PROSOFT 4.0)
over its binary API on TCP port 55957. It covers relays, dimmers, moods (local, timed, general) and flags.

- FastAPI backend keeps one TCP connection to the unit, subscribes to events (`LOG`) and reads initial states (`GET`).
- The browser UI gets live updates over a WebSocket; add it to your phone's home screen for an app-like experience.
- **Read-only by default:** `SET` commands are refused by the server until `TELETASK_READ_ONLY=false`.

## Run on Ubuntu (Docker)

```bash
cp config.example.yaml config.yaml   # fill in your rooms and component numbers from PROSOFT
docker compose up -d --build
```

Open `http://<ubuntu-ip>:8080` on your phone (same LAN). To allow switching, set `TELETASK_READ_ONLY: "false"`
in `docker-compose.yml` and run `docker compose up -d`.

| Variable             | Default         | Meaning                                 |
|----------------------|-----------------|-----------------------------------------|
| `TELETASK_HOST`      | `192.168.0.200` | IP of the central unit                  |
| `TELETASK_PORT`      | `55957`         | DoIP API port                           |
| `TELETASK_READ_ONLY` | `true`          | `false` allows switching outputs        |
| `TELETASK_CONFIG`    | `config.yaml`   | Rooms/components file                   |

There is no login: only expose it on your home LAN (use a VPN for remote access).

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
