# Startup Guide

## 1) Prepare environment

From project root (`OctopusPanel_backend`):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

## 2) Configure app

Main config file is:

- `config/config.json`

Editable fields are:

- `lolz_api_token`
- `telegram_bot_token`
- `telegram_user_id`

Hardcoded runtime values:

- Redis: `redis://localhost:6379/0`
- Main database: `sqlite+aiosqlite:///./data/octopus.db`
- Parse sources database: `sqlite+aiosqlite:///./data/parse_sources.db`

Default runtime folders:

- `data/input`

## 3) Start Redis

ARQ jobs require Redis.

If you have Redis locally, start it. Example with Docker:

```powershell
docker run --name octopus-redis -p 6379:6379 -d redis:7
```

## 4) Start API server

```powershell
python main.py
```

API runs on:

- `http://127.0.0.1:8000`
- Health: `http://127.0.0.1:8000/health`
- Docs: `http://127.0.0.1:8000/docs`

## 5) Start ARQ worker (separate terminal)

Activate the same venv, then run:

```powershell
arq worker.settings.WorkerSettings
```

If `arq` is not on PATH:

```powershell
python -m arq worker.settings.WorkerSettings
```

## 6) Quick run flow

1. Add sources via `POST /parse-sources` or upload a text file via `POST /parse-sources/import`.
2. Enable the rows you want to parse.
3. Call `POST /lolz/parse` with JSON body like `{ "max_accounts_per_link": 5 }` (uses enabled rows from persistent source DB).
4. Track job in `GET /jobs/{job_id}`.
5. Run post jobs via `/g2g/post` or `/z2u/post` endpoints.

## Common issues

- `Redis is unavailable ...` -> Redis is not running at `redis://localhost:6379/0`.
- `LOLZ API token is empty` -> set `lolz_api_token` in config.
- `No enabled parse sources configured` -> add rows to `/parse-sources` and set `enabled=true`.
