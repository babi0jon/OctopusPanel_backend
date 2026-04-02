# Startup Guide

## Overview

This backend starts as two separate host processes:

1. API server: `python3 main.py`
2. ARQ worker: `python3 run_workers.py`

Redis is an external dependency used by ARQ. In this project it runs in Docker, while the API and worker run on the host machine.
The Redis container is intentionally ephemeral: no snapshots, no AOF, no mounted volume.

The backend is API-only. The root URL `/` does not serve a UI and returns `404` by design. Use `/docs` for Swagger UI and `/health` for a health check.

## 1) Prepare the Python environment

From the project root (`OctopusPanel_backend`):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

## 2) Create the required root `.env`

Create `OctopusPanel_backend/.env` with:

```bash
REDIS_URL=redis://127.0.0.1:6379/0
DATABASE_URL=sqlite+aiosqlite:///./data/octopus.db
PARSE_SOURCES_DATABASE_URL=sqlite+aiosqlite:///./data/parse_sources.db
APP_HOST=localhost
APP_PORT=8000
```

Notes:

- `.env` is required.
- `DATABASE_URL` and `PARSE_SOURCES_DATABASE_URL` must point to writable SQLite files under `./data`.
- Redis connection settings come only from `REDIS_URL`, and for this setup it should stay `redis://127.0.0.1:6379/0`.
- API host and port come only from `APP_HOST` and `APP_PORT`.

Application secrets stay in `config/config.json`.
Use `config/config.example.json` as the starting template.

## 3) Make sure Redis is running

The backend expects Redis to be reachable at `REDIS_URL`.

If you use the local Docker setup for Redis, start it before API and worker:

```bash
docker compose up -d redis
```

If your machine uses a different Docker Compose command, use the equivalent command available in your environment. API and worker themselves are not containerized by this guide.

The included Compose service starts Redis with persistence disabled:

- `--save ""`
- `--appendonly no`

## 4) Start the API process

```bash
python3 main.py
```

Expected result:

- Uvicorn starts on `http://localhost:8000`
- startup log shows `db=ok sources_db=ok redis=ok dirs=ok`

Useful endpoints:

- `GET /health`
- `GET /docs`
- `GET /openapi.json`

## 5) Start the worker process

In another terminal from the same project root:

```bash
source .venv/bin/activate
python3 run_workers.py
```

Expected result:

- the worker starts through the dedicated Python launcher
- ARQ logs show the enabled functions it is serving
- startup log shows `Worker startup complete: db=ok sources_db=ok dirs=ok`

## 6) Smoke check

After both processes are running:

1. Open `http://127.0.0.1:8000/health` and confirm `200 OK`
2. Open `http://127.0.0.1:8000/docs`
3. Enqueue a job through an existing API endpoint and confirm the worker picks it up

## Frontend integration

Current local frontend wiring uses the Vite `/api` proxy with backend target `http://127.0.0.1:8000`.

- frontend origin: `http://localhost:5173`
- backend target: `http://127.0.0.1:8000`

The backend CORS configuration is intentionally narrowed to the current frontend origin only.

If the Redis container is restarted, queued ARQ jobs and ARQ-held transient state are lost by design.
